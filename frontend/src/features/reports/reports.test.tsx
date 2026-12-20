import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '../../api/client'
import { findMainMenu, json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'
import { yearMonth } from './api'

type Permissions = Record<string, number[] | null>

function session(permissions: Permissions) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

const WEEKS = ['2026-11-07', '2026-11-14', '2026-11-21', '2026-11-28']

function section(
  fundType: Schemas['FundType'],
  lines: [string, string[]][],
  banked: string[],
): Schemas['FundSection'] {
  const sum = (values: string[]) => values.reduce((a, b) => a + Number(b), 0).toFixed(2)
  const collected = WEEKS.map((_, i) => sum(lines.map(([, w]) => w[i])))
  return {
    fund_type: fundType,
    lines: lines.map(([name, weeks], n) => ({
      fund_account_id: n + (fundType === 'CONFERENCE' ? 1 : 10),
      code: name.toUpperCase(),
      name_sw: name,
      name_en: `${name} (en)`,
      weeks,
      total: sum(weeks),
    })),
    collected,
    collected_total: sum(collected),
    banked,
    banked_total: sum(banked),
    difference: collected.map((c, i) => (Number(c) - Number(banked[i])).toFixed(2)),
    difference_total: (Number(sum(collected)) - Number(sum(banked))).toFixed(2),
  }
}

const REPORT: Schemas['MonthlyConferenceReport'] = {
  year: 2026,
  month: 11,
  church_name: 'Kanisa la Mfano',
  district_name: 'Mtaa wa Mfano',
  conference_name: 'Southern-Eastern Tanzania Conference',
  weeks: WEEKS,
  conference: section(
    'CONFERENCE',
    [
      ['Zaka', ['100000.00', '0.00', '50000.00', '0.00']],
      ['Sadaka 58%', ['5800.00', '0.00', '0.00', '0.00']],
    ],
    ['105000.00', '0.00', '50000.00', '0.00'],
  ),
  local: section(
    'LOCAL',
    [['Sadaka 42%', ['4200.00', '0.00', '0.00', '0.00']]],
    ['4200.00', '0.00', '0.00', '0.00'],
  ),
  income: ['110000.00', '0.00', '50000.00', '0.00'],
  income_total: '160000.00',
  pending_batches: [
    {
      batch_id: 44,
      week_ending_date: '2026-11-28',
      batch_type: 'SABBATH',
      description: null,
      status: 'SUBMITTED',
    },
  ],
  signers: [
    { role: 'Mhazini', name: 'Neema Mushi' },
    { role: 'Mzee wa Kanisa', name: null },
    { role: 'Mchungaji', name: 'Mch. Daudi Mollel' },
  ],
  generated_at: '2026-12-01T08:00:00Z',
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('Taarifa ya Mwezi', () => {
  it('reads a month', () => {
    expect(yearMonth('2026-11')).toEqual([2026, 11])
  })

  it('shows trust and local funds by week, with banked and difference', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'reports.financial': null }),
      'GET /api/v1/reports/monthly-conference': () => json(200, REPORT),
    })
    renderApp('/reports/monthly')
    const nav = await findMainMenu()
    expect(within(nav).getByRole('link', { name: 'Taarifa ya Mwezi' })).toBeInTheDocument()

    const month = await screen.findByLabelText('Mwezi')
    await user.clear(month)
    await user.type(month, '2026-11')
    await waitFor(() =>
      expect(
        api
          .callsTo('GET /api/v1/reports/monthly-conference')
          .some((r) => r.url.includes('year=2026&month=11')),
      ).toBe(true),
    )
    const table = await screen.findByRole('table')
    expect(within(table).getByRole('columnheader', { name: /Wiki 4\s*28\/11\/2026/ }))
    const zaka = within(table).getByRole('row', { name: /^Zaka/ })
    expect(within(zaka).getByText('150,000.00')).toBeInTheDocument()
    // Trust money not yet banked shows in red as the difference.
    const [trustDiff] = within(table).getAllByRole('row', { name: /^Tofauti/ })
    expect(within(trustDiff).getAllByText('800.00')[0]).toHaveClass('text-red-700')
    const income = within(table).getByRole('row', { name: /Jumla ya mapato/ })
    expect(within(income).getByText('160,000.00')).toBeInTheDocument()

    // A batch of the month that is not posted is pointed out.
    expect(screen.getByText(/bado hayajachapishwa/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '28/11/2026' })).toHaveAttribute('href', '/receipts/44')
  })

  it('downloads the PDF and explains when the server cannot print', async () => {
    const user = userEvent.setup()
    const createUrl = vi.fn(() => 'blob:taarifa')
    Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: vi.fn() })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const api = mockApi({
      ...session({ 'reports.financial': null }),
      'GET /api/v1/reports/monthly-conference': (request: Request) =>
        request.url.includes('format=pdf')
          ? problem(503, 'PDF_UNAVAILABLE')
          : request.url.includes('format=xlsx')
            ? new Response('xlsx', { status: 200 })
            : json(200, REPORT),
    })
    renderApp('/reports/monthly')
    await screen.findByRole('table')

    await user.click(screen.getByRole('button', { name: 'Pakua Excel' }))
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1))
    expect(createUrl).toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: 'Pakua PDF' }))
    expect(await screen.findByText(/Seva hii bado haiwezi kutengeneza PDF/)).toBeInTheDocument()
    expect(click).toHaveBeenCalledTimes(1)
    expect(
      api.callsTo('GET /api/v1/reports/monthly-conference').some((r) => r.url.includes('pdf')),
    ).toBe(true)
  })

  it('is not offered to a department leader', async () => {
    mockApi({
      ...session({ 'reports.financial': [6], 'members.read': null }),
    })
    renderApp('/reports/monthly')
    const nav = await findMainMenu()
    expect(within(nav).queryByRole('link', { name: 'Taarifa ya Mwezi' })).not.toBeInTheDocument()
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})
