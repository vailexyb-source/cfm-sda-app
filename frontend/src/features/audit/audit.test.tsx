import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'
import { fieldChanges } from './api'

// Made-up people only (PDPA 2022).
function session(permissions: Record<string, number[] | null>) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

const FACETS: Schemas['AuditFacets'] = {
  actions: ['LOGIN', 'UPDATE', 'VOID'],
  entity_types: ['member', 'receipt'],
  users: [{ id: 4, full_name: 'Neema Mhazini', username: 'neema' }],
}

function entry(overrides: Partial<Schemas['AuditLogOut']> = {}): Schemas['AuditLogOut'] {
  return {
    id: 901,
    occurred_at: '2026-12-19T07:05:00',
    user_id: 4,
    user_name: 'Neema Mhazini',
    username: 'neema',
    action: 'UPDATE',
    entity_type: 'member',
    entity_id: '12',
    before_data: { phone: '+255712000111', residence: 'Mikongeni' },
    after_data: { phone: '+255713000222', residence: 'Mikongeni' },
    ip_address: '10.0.0.5',
    user_agent: 'Firefox',
    request_id: 'abc-123',
    ...overrides,
  }
}

const page = (items: Schemas['AuditLogOut'][], total = items.length) => ({
  items,
  total,
  page: 1,
  page_size: 50,
})

describe('field changes', () => {
  it('lines up before and after and marks what changed', () => {
    expect(fieldChanges({ a: 1, b: 'x' }, { a: 2, b: 'x', c: { d: 1 } })).toEqual([
      { field: 'a', before: '1', after: '2', changed: true },
      { field: 'b', before: 'x', after: 'x', changed: false },
      { field: 'c', before: '—', after: '{"d":1}', changed: true },
    ])
    expect(fieldChanges(null, { a: 1 })).toEqual([
      { field: 'a', before: '—', after: '1', changed: false },
    ])
  })
})

describe('Kumbukumbu za ukaguzi', () => {
  it('shows who did what, its values, and filters', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'audit.read': null }),
      'GET /api/v1/audit-logs/facets': () => json(200, FACETS),
      'GET /api/v1/audit-logs': () =>
        json(
          200,
          page([
            entry(),
            entry({
              id: 900,
              user_id: null,
              user_name: null,
              username: null,
              action: 'LOGIN_FAILED',
              entity_type: 'user',
              entity_id: null,
              before_data: null,
              after_data: { username: 'mgeni' },
            }),
          ]),
        ),
    })
    renderApp('/')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    await user.click(within(nav).getByRole('link', { name: 'Kumbukumbu za ukaguzi' }))

    const row = (await screen.findByRole('cell', { name: 'Imebadilishwa' })).closest('tr')!
    expect(within(row).getByText('Neema Mhazini')).toBeInTheDocument()
    expect(within(row).getByText('Mshiriki')).toBeInTheDocument()
    expect(within(row).getByText('#12')).toBeInTheDocument()
    const failed = screen.getByRole('cell', { name: 'Kuingia kumeshindikana' }).closest('tr')!
    expect(within(failed).getByText('Mfumo')).toBeInTheDocument()

    await user.click(within(row).getByRole('button', { name: 'Maelezo' }))
    const values = screen.getByRole('table', { name: 'Thamani za kumbukumbu 901' })
    const phone = within(values).getByText('phone').closest('tr')!
    expect(phone).toHaveClass('bg-amber-50')
    expect(within(phone).getByText('+255713000222')).toBeInTheDocument()
    expect(within(values).getByText('residence').closest('tr')).not.toHaveClass('bg-amber-50')
    expect(screen.getByText('10.0.0.5')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Mtumiaji'), '4')
    await user.selectOptions(screen.getByLabelText('Kitendo'), 'VOID')
    await user.type(screen.getByLabelText('Kuanzia'), '2026-12-01')
    await waitFor(() => {
      const last = new URL(api.callsTo('GET /api/v1/audit-logs').at(-1)!.url).searchParams
      expect(last.get('user_id')).toBe('4')
      expect(last.get('action')).toBe('VOID')
      expect(last.get('date_from')).toBe('2026-12-01')
    })
  })

  it('explains when the download is too large', async () => {
    const user = userEvent.setup()
    mockApi({
      ...session({ 'audit.read': null }),
      'GET /api/v1/audit-logs/facets': () => json(200, FACETS),
      'GET /api/v1/audit-logs': () => json(200, page([entry()], 25_000)),
      'GET /api/v1/audit-logs/export': () => problem(422, 'EXPORT_TOO_LARGE'),
    })
    renderApp('/settings/audit-log')
    await user.click(await screen.findByRole('button', { name: 'Pakua Excel' }))
    expect(await screen.findByText(/Kumbukumbu ni nyingi mno/)).toBeInTheDocument()
  })

  it('is closed to those who may not read the log', async () => {
    mockApi(session({ 'members.read': null }))
    renderApp('/settings/audit-log')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Menyu kuu' })
    expect(
      within(nav).queryByRole('link', { name: 'Kumbukumbu za ukaguzi' }),
    ).not.toBeInTheDocument()
  })
})
