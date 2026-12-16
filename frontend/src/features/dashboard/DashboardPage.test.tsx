import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, renderApp, tokens } from '../../test/api'

type Permissions = Record<string, number[] | null>

function session(permissions: Permissions, board: Schemas['Dashboard']) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
    'GET /api/v1/dashboard': () => json(200, board),
  }
}

const trend: Schemas['MonthTotals'][] = Array.from({ length: 12 }, (_, i) => {
  const m = i + 1
  return {
    year: 2026,
    month: m,
    conference: (m * 10000).toFixed(2),
    local: (m * 5000).toFixed(2),
    spent: m === 12 ? '4500.00' : '1000.00',
  }
})

const FULL: Schemas['Dashboard'] = {
  today: '2026-12-09',
  money: {
    periods: [
      {
        period: 'week',
        first: '2026-12-06',
        last: '2026-12-12',
        conference: '56960.00',
        local: '10040.00',
        spent: '0.00',
      },
      {
        period: 'month',
        first: '2026-12-01',
        last: '2026-12-31',
        conference: '120000.00',
        local: '60000.00',
        spent: '4500.00',
      },
      {
        period: 'year',
        first: '2026-01-01',
        last: '2026-12-31',
        conference: '780000.00',
        local: '390000.00',
        spent: '15500.00',
      },
    ],
    trend,
  },
  todo: [
    { key: 'requests', count: 2 },
    { key: 'vouchers_approve', count: 0 },
    { key: 'budgets_approve', count: 1 },
  ],
  membership: { active: 214, non_members: 1 },
  asset_alerts: null,
}

function asset(id: number, name: string, expiry: string, days: number): Schemas['AssetListItem'] {
  return {
    id,
    asset_tag: `CFM-VEH-000${id}`,
    name,
    category: { id: 5, name: 'Magari' },
    condition: 'GOOD',
    cost: null,
    custodian: null,
    department: null,
    location: null,
    quantity: 1,
    status: 'ACTIVE',
    expiry_type: 'INSURANCE',
    expiry_date: expiry,
    expires_in_days: days,
  }
}

describe('Dashibodi', () => {
  it('shows the money, the trend, what is waiting and the membership', async () => {
    const user = userEvent.setup()
    mockApi(session({ 'reports.financial': null, 'members.read': null }, FULL))
    renderApp('/')
    const week = await screen.findByRole('article', { name: 'Wiki hii' })
    expect(within(week).getByTestId('income-week')).toHaveTextContent('67,000.00')
    expect(within(week).getByText('06/12/2026 – 12/12/2026')).toBeInTheDocument()
    const year = screen.getByRole('article', { name: 'Mwaka wa fedha hadi sasa' })
    expect(within(year).getByText('15,500.00')).toBeInTheDocument()

    // The chart reads by keyboard, and as a table.
    const chart = screen.getByRole('img', { name: 'Mapato na matumizi, miezi 12 iliyopita' })
    chart.focus()
    await user.keyboard('{ArrowLeft}')
    const tip = await screen.findByRole('status')
    expect(tip).toHaveTextContent(/Desemba 2026|December 2026/)
    expect(tip).toHaveTextContent('120,000.00')
    fireEvent.keyDown(chart, { key: 'Escape' })
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    await user.click(screen.getByText('Onyesha kama jedwali'))
    expect(screen.getAllByRole('row')).toHaveLength(13)

    const todo = screen.getByRole('region', { name: 'Kazi zinazokusubiri' })
    expect(within(todo).getByRole('link', { name: /Maombi ya fedha\s*2/ })).toHaveAttribute(
      'href',
      '/fund-requests',
    )
    expect(within(todo).getByRole('link', { name: /Bajeti za kuidhinisha\s*1/ })).toHaveAttribute(
      'href',
      '/budgets',
    )
    // Nothing waiting: not listed.
    expect(within(todo).queryByText('Hati za malipo za kuidhinisha')).not.toBeInTheDocument()
    expect(screen.getByTestId('members-active')).toHaveTextContent('214')
    expect(screen.getByText(/Na 1 asiye mshiriki/)).toBeInTheDocument()
  })

  it('shows a department leader only their to-do list', async () => {
    mockApi(
      session(
        { 'requests.create': [6] },
        {
          today: '2026-12-09',
          money: null,
          todo: [{ key: 'requests', count: 0 }],
          membership: null,
          asset_alerts: null,
        },
      ),
    )
    renderApp('/')
    expect(await screen.findByText('Hakuna kazi inayokusubiri kwa sasa.')).toBeInTheDocument()
    expect(screen.queryByRole('article')).not.toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
    expect(screen.queryByText('Washiriki')).not.toBeInTheDocument()
  })

  it('shows the assets that expire and the disposals waiting', async () => {
    mockApi(
      session(
        { 'assets.read': null, 'assets.approve': null },
        {
          today: '2026-12-09',
          money: null,
          todo: [
            { key: 'disposals_approve', count: 1 },
            { key: 'disposals_complete', count: 0 },
          ],
          membership: null,
          asset_alerts: {
            alert_days: 30,
            expired: 1,
            expiring: 2,
            items: [
              asset(1, 'Gari la kanisa', '2026-12-01', -8),
              asset(2, 'Jenereta', '2026-12-20', 11),
              asset(3, 'Kinanda', '2027-01-05', 27),
            ],
          },
        },
      ),
    )
    renderApp('/')
    const card = await screen.findByRole('region', { name: 'Mali zinazohitaji kuangaliwa' })
    expect(within(card).getByTestId('asset-alerts')).toHaveTextContent(
      '1 imekwisha2 zinaisha ndani ya siku 30',
    )
    expect(within(card).getByRole('link', { name: 'Gari la kanisa' })).toHaveAttribute(
      'href',
      '/assets/1',
    )
    expect(within(card).getByRole('link', { name: 'Zione kwenye rejista' })).toHaveAttribute(
      'href',
      '/assets?expiring=1',
    )
    const todo = screen.getByRole('region', { name: 'Kazi zinazokusubiri' })
    expect(
      within(todo).getByRole('link', { name: /Uondoaji wa mali wa kuamua\s*1/ }),
    ).toHaveAttribute('href', '/asset-disposals')
  })

  it('says when no asset is about to expire', async () => {
    mockApi(
      session(
        { 'assets.read': null },
        {
          today: '2026-12-09',
          money: null,
          todo: [],
          membership: null,
          asset_alerts: { alert_days: 30, expired: 0, expiring: 0, items: [] },
        },
      ),
    )
    renderApp('/')
    expect(
      await screen.findByText('Hakuna mali inayoisha ndani ya siku 30 zijazo.'),
    ).toBeInTheDocument()
    expect(screen.queryByTestId('asset-alerts')).not.toBeInTheDocument()
  })
})
