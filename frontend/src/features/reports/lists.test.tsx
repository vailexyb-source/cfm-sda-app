import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'

type Permissions = Record<string, number[] | null>

function session(permissions: Permissions) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

function report(title: string, tables: Schemas['ReportTable'][]): Schemas['ListReport'] {
  return {
    report: 'membership-stats-2026-01-01-2026-12-31',
    title,
    church_name: 'Kanisa la Mikongeni',
    period: '01/01/2026 hadi 31/12/2026',
    notes: ['Idadi za sasa hadi 16/12/2026.'],
    tables,
    signers: [{ role: 'Karani', name: null }],
    generated_on: '2026-12-16',
  }
}

const STATS = report('TAKWIMU ZA WASHIRIKI', [
  {
    title: 'WASHIRIKI KWA HALI',
    columns: [
      { label: 'Hali', kind: 'text' },
      { label: 'Idadi', kind: 'number' },
    ],
    rows: [
      ['Hai', 1214],
      ['Amefariki', 3],
    ],
    total: ['JUMLA', 1217],
  },
])

const REGISTER = report('DAFTARI LA WASHIRIKI', [
  {
    title: null,
    columns: [
      { label: 'Na.', kind: 'number' },
      { label: 'Jina', kind: 'text' },
      { label: 'Tarehe ya kujiunga', kind: 'date' },
    ],
    rows: [[1, 'Anna Mollel', '2019-04-06']],
    total: null,
  },
])

describe('Ripoti za washiriki', () => {
  it('shows the statistics, then the register of one status', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'members.read': null }),
      'GET /api/v1/reports/membership': (request: Request) =>
        json(200, request.url.includes('type=register') ? REGISTER : STATS),
    })
    renderApp('/reports/membership')

    const byStatus = await screen.findByRole('region', { name: 'WASHIRIKI KWA HALI' })
    expect(within(byStatus).getByText('1,214')).toBeInTheDocument()
    expect(within(byStatus).getByText('1,217')).toBeInTheDocument()
    expect(screen.getByText('Kipindi: 01/01/2026 hadi 31/12/2026')).toBeInTheDocument()
    const first = api.callsTo('GET /api/v1/reports/membership')[0]
    expect(first.url).toContain('type=stats')
    expect(first.url).toMatch(/date_from=\d{4}-01-01/)

    await user.selectOptions(screen.getByLabelText('Ripoti'), 'register')
    await user.selectOptions(screen.getByLabelText('Hali'), 'DECEASED')
    expect(await screen.findByText('Anna Mollel')).toBeInTheDocument()
    expect(screen.getByText('06/04/2019')).toBeInTheDocument()
    await waitFor(() =>
      expect(
        api
          .callsTo('GET /api/v1/reports/membership')
          .some((r) => r.url.includes('type=register') && r.url.includes('status=DECEASED')),
      ).toBe(true),
    )
  })

  it('downloads Excel, and explains when the server cannot print the PDF', async () => {
    const user = userEvent.setup()
    Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:list'), revokeObjectURL: vi.fn() })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    mockApi({
      ...session({ 'members.read': null }),
      'GET /api/v1/reports/membership': (request: Request) =>
        request.url.includes('format=pdf')
          ? problem(503, 'PDF_UNAVAILABLE')
          : request.url.includes('format=xlsx')
            ? new Response('xlsx', { status: 200 })
            : json(200, STATS),
    })
    renderApp('/reports/membership')
    await screen.findByRole('region', { name: 'WASHIRIKI KWA HALI' })

    await user.click(screen.getByRole('button', { name: 'Pakua Excel' }))
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1))
    await user.click(screen.getByRole('button', { name: 'Pakua PDF' }))
    expect(await screen.findByText(/Seva hii bado haiwezi kutengeneza PDF/)).toBeInTheDocument()
    expect(click).toHaveBeenCalledTimes(1)
  })

  it('says when the period ends before it starts', async () => {
    mockApi({
      ...session({ 'members.read': null }),
      'GET /api/v1/reports/membership': () => problem(422, 'PERIOD_INVALID'),
    })
    renderApp('/reports/membership')
    expect(await screen.findByText('Kipindi kinaisha kabla hakijaanza.')).toBeInTheDocument()
  })

  it('is not offered to a department-limited member reader', async () => {
    mockApi({ ...session({ 'members.read': [6] }) })
    renderApp('/reports/membership')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).queryByRole('link', { name: 'Ripoti za washiriki' })).toBeNull()
  })
})

describe('Ripoti za mali', () => {
  it('shows the register with its total and asks for a period only for disposals', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'assets.read': null }),
      'GET /api/v1/reports/assets': () =>
        json(
          200,
          report('DAFTARI LA MALI ZA KANISA', [
            {
              title: null,
              columns: [
                { label: 'Jina', kind: 'text' },
                { label: 'Thamani (TZS)', kind: 'money' },
              ],
              rows: [['Kinanda', '1250000.00']],
              total: ['JUMLA', '1250000.00'],
            },
          ]),
        ),
    })
    renderApp('/reports/assets')
    expect(await screen.findByText('Kinanda')).toBeInTheDocument()
    expect(screen.getAllByText('1,250,000.00')).toHaveLength(2)
    expect(screen.queryByLabelText('Kuanzia')).not.toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Ripoti'), 'disposed')
    expect(screen.getByLabelText('Kuanzia')).toBeInTheDocument()
    await waitFor(() =>
      expect(
        api
          .callsTo('GET /api/v1/reports/assets')
          .some((r) => r.url.includes('type=disposed') && r.url.includes('date_from=')),
      ).toBe(true),
    )
  })
})
