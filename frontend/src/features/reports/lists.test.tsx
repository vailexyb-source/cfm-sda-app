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
    confidential: false,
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

const STATEMENT: Schemas['ListReport'] = {
  ...report('TAARIFA YA MICHANGO YA MSHIRIKI', [
    {
      title: 'MUHTASARI KWA AINA YA MCHANGO',
      columns: [
        { label: 'Na.', kind: 'number' },
        { label: 'Aina ya mchango', kind: 'text' },
        { label: 'Kiasi (TSh)', kind: 'money' },
      ],
      rows: [[1, 'Zaka', '20000.00']],
      total: [null, 'JUMLA', '20000.00'],
    },
  ]),
  report: 'michango-M-0012',
  confidential: true,
}

describe('Taarifa ya michango', () => {
  it('opens from a member link, marked confidential, and changes to a household', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'giving.read': null, 'members.read': null }),
      'GET /api/v1/members/12': () =>
        json(200, { id: 12, full_name: 'Anna Mollel', member_no: 'M-0012' }),
      'GET /api/v1/households': () =>
        json(200, { items: [{ id: 4, name: 'Familia ya Mollel' }], total: 1, page: 1 }),
      'GET /api/v1/reports/giving-statement': () => json(200, STATEMENT),
    })
    renderApp('/reports/giving?member_id=12')

    const summary = await screen.findByRole('region', { name: 'MUHTASARI KWA AINA YA MCHANGO' })
    expect(within(summary).getAllByText('20,000.00')).toHaveLength(2)
    expect(screen.getByText('SIRI')).toBeInTheDocument()
    expect(await screen.findByDisplayValue('Anna Mollel')).toBeInTheDocument()
    expect(screen.getByText('M-0012')).toBeInTheDocument()
    expect(api.callsTo('GET /api/v1/reports/giving-statement')[0].url).toContain('member_id=12')

    await user.click(screen.getByRole('radio', { name: 'Familia' }))
    expect(screen.getByText('Chagua mshiriki au familia ili kuona taarifa.')).toBeInTheDocument()
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Familia' }), '4')
    await waitFor(() =>
      expect(
        api
          .callsTo('GET /api/v1/reports/giving-statement')
          .some((r) => r.url.includes('household_id=4') && !r.url.includes('member_id')),
      ).toBe(true),
    )
  })

  it('finds a member by phone in the drop-down and shows their statement', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'giving.read': null, 'members.read': null }),
      'GET /api/v1/members': () =>
        json(200, {
          items: [
            { id: 12, full_name: 'Anna Mollel', member_no: 'M-0012', phone: '+255712345678' },
          ],
          total: 1,
          page: 1,
        }),
      'GET /api/v1/members/12': () =>
        json(200, { id: 12, full_name: 'Anna Mollel', member_no: 'M-0012' }),
      'GET /api/v1/households': () => json(200, { items: [], total: 0, page: 1 }),
      'GET /api/v1/reports/giving-statement': () => json(200, STATEMENT),
    })
    renderApp('/reports/giving')

    const box = await screen.findByRole('combobox', { name: 'Mshiriki' })
    await user.click(box)
    await user.type(box, '0712 345')
    await waitFor(() =>
      expect(api.callsTo('GET /api/v1/members').some((r) => r.url.includes('q=0712'))).toBe(true),
    )
    await user.click(await screen.findByRole('option', { name: /Anna Mollel/ }))
    await waitFor(() =>
      expect(api.callsTo('GET /api/v1/reports/giving-statement')[0].url).toContain('member_id=12'),
    )
    expect(await screen.findByDisplayValue('Anna Mollel')).toBeInTheDocument()
  })

  it('is closed to those who may not see individual giving', async () => {
    mockApi(session({ 'members.read': null, 'reports.financial': null }))
    renderApp('/reports/giving?member_id=12')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Taarifa za michango' })).not.toBeInTheDocument()
  })
})

describe('Michango yangu', () => {
  it('shows the member their own statement, from the menu', async () => {
    const api = mockApi({
      ...session({ 'giving.own': null }),
      'GET /api/v1/reports/my-giving': () => json(200, STATEMENT),
    })
    renderApp('/')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    await userEvent.setup().click(within(nav).getByRole('link', { name: 'Michango yangu' }))
    const summary = await screen.findByRole('region', { name: 'MUHTASARI KWA AINA YA MCHANGO' })
    expect(within(summary).getAllByText('20,000.00')).toHaveLength(2)
    const call = api.callsTo('GET /api/v1/reports/my-giving')[0]
    expect(call.url).not.toContain('member_id') // the server decides whose statement it is
    expect(within(nav).queryByRole('link', { name: 'Taarifa za michango' })).not.toBeInTheDocument()
  })
})
