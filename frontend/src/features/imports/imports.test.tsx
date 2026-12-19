import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, renderApp, tokens } from '../../test/api'
import { choiceValue, parseChoice } from './api'

// Made-up givers only (PDPA 2022).
function session(permissions: Record<string, number[] | null>) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}
const TREASURER = { 'imports.run': null, 'giving.read': null, 'receipts.write': null }

const WEEK: Schemas['WeekOut'] = {
  key: 'JANUARY!2',
  sheet: 'JANUARY',
  row: 2,
  date_text: '16/`12/2023',
  detected_date: '2023-12-16',
  week_date: '2023-12-16',
  include: true,
  receipts: 2,
  total: '15300.00',
  totals: [
    { code: 'ZAKA', imported: '2500.00', workbook: '3500.00', difference: '-1000.00' },
    { code: 'SADAKA_PAMOJA', imported: '12800.00', workbook: null, difference: '12800.00' },
  ],
  rows: [
    {
      row: 7,
      name: 'SHEMASI MKUU',
      receipt_no: '1341121',
      amounts: { SADAKA_PAMOJA: '12800.00' },
      notes: [],
      giver_key: 'SHEMASI MKUU',
    },
    {
      row: 8,
      name: 'Asha Majaribio',
      receipt_no: '1341122',
      amounts: { ZAKA: '2500.00' },
      notes: [],
      giver_key: 'ASHA MAJARIBIO',
    },
  ],
  notes: [],
}

function detail(overrides: Partial<Schemas['ImportDetail']> = {}): Schemas['ImportDetail'] {
  return {
    id: 7,
    file_name: 'HAZINA 2023.xlsx',
    status: 'STAGED',
    weeks: 1,
    receipts: 2,
    total: '15300.00',
    batch_ids: [],
    created_by_name: 'Neema Mhazini',
    created_at: '2026-12-19T08:00:00',
    finished_at: null,
    empty_weeks: 4,
    categories: [
      { code: 'ZAKA', name_sw: 'Zaka', name_en: 'Tithe' },
      { code: 'SADAKA_PAMOJA', name_sw: 'Sadaka ya Pamoja', name_en: 'Combined Offering' },
    ],
    weeks_detail: [WEEK],
    givers: [
      {
        key: 'SHEMASI MKUU',
        name: 'SHEMASI MKUU',
        suggestions: [],
        choice: { giver_type: 'ANONYMOUS', member_id: null, household_id: null },
        automatic: false,
        rows: 1,
        total: '12800.00',
      },
      {
        key: 'ASHA MAJARIBIO',
        name: 'Asha Majaribio',
        suggestions: [
          { giver_type: 'MEMBER', id: 41, name: 'Asha Majaribu', detail: 'M-0041', score: 0.93 },
        ],
        choice: { giver_type: 'VISITOR', member_id: null, household_id: null },
        automatic: false,
        rows: 1,
        total: '2500.00',
      },
    ],
    problems: [
      {
        code: 'TOTALS_DIFFER',
        message: 'JANUARY, row 2: ZAKA rows add up to 2500.00, the workbook total says 3500.00',
        week: 'JANUARY!2',
        row: null,
        blocking: false,
      },
    ],
    ...overrides,
  }
}

describe('giver choices', () => {
  it('round-trip through the select value', () => {
    for (const choice of [
      { giver_type: 'MEMBER', member_id: 4 },
      { giver_type: 'HOUSEHOLD', household_id: 9 },
      { giver_type: 'VISITOR' },
      { giver_type: 'ANONYMOUS' },
    ] as const) {
      expect(parseChoice(choiceValue(choice))).toEqual(choice)
    }
  })
})

describe('Kuingiza Hazina', () => {
  it('uploads a workbook as the request body and opens its review', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(TREASURER),
      'GET /api/v1/imports': () => json(200, { items: [] }),
      'POST /api/v1/imports/hazina': () => json(201, detail()),
      'GET /api/v1/imports/7': () => json(200, detail()),
    })
    renderApp('/')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    await user.click(within(nav).getByRole('link', { name: 'Kuingiza Hazina' }))
    expect(await screen.findByText('Bado hakuna faili lililopakiwa.')).toBeInTheDocument()

    const file = new File(['PK-workbook'], 'HAZINA 2023.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    })
    await user.upload(screen.getByLabelText('Faili la Hazina'), file)

    expect(await screen.findByRole('heading', { name: 'HAZINA 2023.xlsx' })).toBeInTheDocument()
    const [sent] = api.callsTo('POST /api/v1/imports/hazina')
    expect(new URL(sent.url).searchParams.get('file_name')).toBe('HAZINA 2023.xlsx')
    expect(sent.headers.get('content-type')).toContain('spreadsheetml')
    expect(await sent.text()).toBe('PK-workbook')
    expect(screen.getByText('Wiki 4 tupu zimerukwa.')).toBeInTheDocument()
    expect(
      screen.getByText('Jumla ya mistari na jumla ya faili zinatofautiana'),
    ).toBeInTheDocument()
  })

  it('reviews dates and givers, then imports', async () => {
    const user = userEvent.setup()
    const blocked = detail({
      problems: [
        {
          code: 'GIVER_REQUIRED',
          message: 'Asha Majaribio: choose the member',
          week: null,
          row: null,
          blocking: true,
        },
      ],
    })
    const api = mockApi({
      ...session(TREASURER),
      'GET /api/v1/imports/7': () => json(200, blocked),
      'PATCH /api/v1/imports/7': () => json(200, detail()),
      'POST /api/v1/imports/7/commit': () =>
        json(200, detail({ status: 'COMMITTED', batch_ids: [501], weeks_detail: [], givers: [] })),
    })
    renderApp('/settings/imports/7')
    expect(await screen.findByText('Chagua mshiriki au kaya')).toBeInTheDocument()
    const commit = screen.getByRole('button', { name: 'Ingiza' })
    expect(commit).toBeDisabled()
    expect(screen.getByText('Kama ilivyoandikwa: 16/`12/2023')).toBeInTheDocument()

    await user.selectOptions(
      screen.getByLabelText('Asha Majaribio ni nani'),
      'Mshiriki: Asha Majaribu · M-0041',
    )
    await waitFor(() => expect(api.callsTo('PATCH /api/v1/imports/7')).toHaveLength(1))
    expect(await api.callsTo('PATCH /api/v1/imports/7')[0].json()).toEqual({
      weeks: [],
      givers: [{ key: 'ASHA MAJARIBIO', choice: { giver_type: 'MEMBER', member_id: 41 } }],
    })

    const date = screen.getByLabelText('Tarehe ya wiki ya JANUARY, mstari 2')
    await user.clear(date)
    await user.type(date, '2023-12-23')
    await user.tab()
    await waitFor(() => expect(api.callsTo('PATCH /api/v1/imports/7')).toHaveLength(2))
    expect(await api.callsTo('PATCH /api/v1/imports/7')[1].json()).toEqual({
      weeks: [{ key: 'JANUARY!2', week_date: '2023-12-23' }],
      givers: [],
    })

    await user.click(screen.getByRole('button', { name: 'Onyesha mistari' }))
    expect(screen.getByRole('cell', { name: '1341121' })).toBeInTheDocument()

    await waitFor(() => expect(screen.getByRole('button', { name: 'Ingiza' })).toBeEnabled())
    await user.click(screen.getByRole('button', { name: 'Ingiza' }))
    const dialog = screen.getByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Ingiza' }))
    expect(await screen.findByRole('link', { name: 'Kundi 501' })).toHaveAttribute(
      'href',
      '/receipts/501',
    )
  })

  it('is closed to those who may import but not see giving', async () => {
    mockApi(session({ 'imports.run': null }))
    renderApp('/settings/imports')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).queryByRole('link', { name: 'Kuingiza Hazina' })).not.toBeInTheDocument()
  })
})
