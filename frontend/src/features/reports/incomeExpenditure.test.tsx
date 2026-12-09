import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, renderApp, tokens } from '../../test/api'

type Permissions = Record<string, number[] | null>

function session(permissions: Permissions) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

type Line = Schemas['BudgetLineYtd']

function line(code: string | null, name: string, v: [string, string, string, string]): Line {
  const [actual, annual, ytd, variance] = v
  return {
    code,
    name_sw: name,
    name_en: `${name} (en)`,
    actual,
    budget_annual: annual,
    budget_ytd: ytd,
    variance,
  }
}

function section(lines: Line[]): Schemas['BudgetSection'] {
  const sum = (k: keyof Line) => lines.reduce((a, x) => a + Number(x[k]), 0).toFixed(2)
  return {
    lines,
    actual: sum('actual'),
    budget_annual: sum('budget_annual'),
    budget_ytd: sum('budget_ytd'),
    variance: sum('variance'),
  }
}

const REPORT: Schemas['IncomeExpenditureReport'] = {
  year: 2026,
  month: 3,
  church_name: 'Kanisa la Mfano',
  fiscal_year: 2026,
  fiscal_start: '2026-01-01',
  through: '2026-03-31',
  months_elapsed: 3,
  budget: { id: 5, revision_no: 1, board_minute_ref: 'BK-7/2026' },
  conference: section([
    line('C_ZAKA', 'Zaka', ['250000.00', '1200000.00', '300000.00', '-50000.00']),
  ]),
  local: section([
    line('L_SADAKA_42', 'Sadaka 42%', ['80000.00', '300000.00', '75000.00', '5000.00']),
  ]),
  expense: section([line('KWAYA', 'Kwaya', ['20000.00', '120000.00', '30000.00', '10000.00'])]),
  balance: '60000.00',
  bank_balance: '59000.00',
  bank_as_of: '2026-03-28',
  bank_missing: 1,
  reconciliation_difference: '-1000.00',
  generated_at: '2026-04-01T08:00:00Z',
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('Mapato na Matumizi dhidi ya Bajeti', () => {
  it('shows actual, budget to date and variance, and the bank comparison', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'reports.financial': null }),
      'GET /api/v1/reports/income-expenditure-budget': () => json(200, REPORT),
    })
    renderApp('/reports/income-expenditure')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).getByRole('link', { name: 'Mapato na Matumizi' })).toBeInTheDocument()

    const month = await screen.findByLabelText('Mwezi')
    await user.clear(month)
    await user.type(month, '2026-03')
    await waitFor(() =>
      expect(
        api
          .callsTo('GET /api/v1/reports/income-expenditure-budget')
          .some((r) => r.url.includes('year=2026&month=3')),
      ).toBe(true),
    )
    const table = await screen.findByRole('table')
    const zaka = within(table).getByRole('row', { name: /^Zaka/ })
    expect(within(zaka).getByText('300,000.00')).toBeInTheDocument()
    expect(within(zaka).getByText('-50,000.00')).toHaveClass('text-red-700')
    const kwaya = within(table).getByRole('row', { name: /^Kwaya/ })
    expect(within(kwaya).getByText('10,000.00')).not.toHaveClass('text-red-700')
    expect(screen.getByText(/Mwezi wa 3 wa mwaka wa fedha 2026/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Bajeti ya 2026, marekebisho 1/ })).toHaveAttribute(
      'href',
      '/budgets/5',
    )
    expect(screen.getByText('59,000.00')).toBeInTheDocument()
    expect(screen.getByText('-1,000.00')).toHaveClass('text-red-700')
    expect(screen.getByText(/Akaunti 1 ya mahalia haina salio/)).toBeInTheDocument()
  })

  it('warns when the year has no approved budget', async () => {
    mockApi({
      ...session({ 'reports.financial': null }),
      'GET /api/v1/reports/income-expenditure-budget': () =>
        json(200, {
          ...REPORT,
          budget: null,
          bank_balance: null,
          bank_as_of: null,
          reconciliation_difference: null,
        }),
    })
    renderApp('/reports/income-expenditure')
    expect(await screen.findByText(/Hakuna bajeti iliyoidhinishwa/)).toBeInTheDocument()
    expect(screen.getByText('Haijaandikwa')).toBeInTheDocument()
  })

  it('is not offered to a department leader', async () => {
    mockApi({ ...session({ 'reports.financial': [6], 'members.read': null }) })
    renderApp('/reports/income-expenditure')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).queryByRole('link', { name: 'Mapato na Matumizi' })).not.toBeInTheDocument()
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})
