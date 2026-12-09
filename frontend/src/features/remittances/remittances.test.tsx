import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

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

function owed(overrides: Partial<Schemas['Outstanding']> = {}) {
  return {
    year: 2026,
    month: 11,
    funds: [
      {
        fund_account_id: 1,
        code: 'C_ZAKA',
        name_sw: 'Zaka',
        name_en: 'Tithe',
        owed: '500000.00',
        remitted: '0.00',
        outstanding: '500000.00',
      },
      {
        fund_account_id: 2,
        code: 'C_SADAKA_58',
        name_sw: 'Sadaka 58%',
        name_en: 'Offering 58%',
        owed: '58000.00',
        remitted: '58000.00',
        outstanding: '0.00',
      },
    ],
    owed: '558000.00',
    remitted: '58000.00',
    outstanding: '500000.00',
    earlier_outstanding: '12000.00',
    ...overrides,
  } satisfies Schemas['Outstanding']
}

function sent(overrides: Partial<Schemas['RemittanceOut']> = {}) {
  return {
    id: 7,
    period_year: 2026,
    period_month: 11,
    remittance_date: '2026-12-02',
    reference: 'TT-55',
    bank_account_id: null,
    bank_account_name: null,
    total_amount: '400000.00',
    status: 'ACTIVE',
    notes: null,
    void_reason: null,
    voided_by_name: null,
    voided_at: null,
    created_by_name: 'Mweka Hazina',
    created_at: '2026-12-02T08:00:00Z',
    lines: [
      {
        fund_account_id: 1,
        code: 'C_ZAKA',
        name_sw: 'Zaka',
        name_en: 'Tithe',
        amount: '400000.00',
      },
    ],
    ...overrides,
  } satisfies Schemas['RemittanceOut']
}

describe('Conference remittances', () => {
  it('sends what the month still owes, never more', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'banking.manage': null }),
      'GET /api/v1/remittances/outstanding': () => json(200, owed()),
      'GET /api/v1/remittances': () => json(200, []),
      'GET /api/v1/bank-accounts': () => json(200, []),
      'POST /api/v1/remittances': () => json(201, sent()),
    })
    renderApp('/remittances')

    const form = await screen.findByRole('form', { name: /Peleka fedha za amana/ })
    expect(screen.getByText('Miezi iliyopita bado inadaiwa 12,000.00.')).toBeInTheDocument()
    const zaka = within(form).getByLabelText('Kiasi cha kupeleka kwa Zaka')
    // Filled in with what is still owed; nothing for a fund already paid.
    expect(zaka).toHaveValue('500000.00')
    expect(within(form).getByLabelText('Kiasi cha kupeleka kwa Sadaka 58%')).toHaveValue('')
    await user.clear(zaka)
    await user.type(zaka, '500000.01')
    await user.click(within(form).getByRole('button', { name: 'Hifadhi malipo' }))
    expect(within(form).getByText('Si zaidi ya 500,000.00')).toBeInTheDocument()
    expect(api.callsTo('POST /api/v1/remittances')).toHaveLength(0)

    await user.clear(zaka)
    await user.type(zaka, '400,000')
    expect(within(form).getByTestId('remit-total')).toHaveTextContent('400,000.00')
    await user.type(within(form).getByLabelText('Kumbukumbu (si lazima)'), 'TT-55')
    await user.click(within(form).getByRole('button', { name: 'Hifadhi malipo' }))
    expect(await screen.findByText('Malipo ya 400,000.00 yamehifadhiwa.')).toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/remittances')[0].json()
    expect(body).toMatchObject({
      total_amount: '400000.00',
      reference: 'TT-55',
      lines: [{ fund_account_id: 1, amount: '400000.00' }],
    })
  })

  it('shows the pastor what is owed and sent, without recording', async () => {
    mockApi({
      ...session({ 'reports.financial': null }),
      'GET /api/v1/remittances/outstanding': () => json(200, owed()),
      'GET /api/v1/remittances': () => json(200, [sent()]),
    })
    renderApp('/remittances')

    const table = await screen.findByRole('table', { name: 'Deni la mwezi' })
    expect(within(table).getByTestId('month-outstanding')).toHaveTextContent('500,000.00')
    expect(screen.queryByRole('form')).toBeNull()
    const list = screen.getByRole('table', { name: 'Fedha zilizopelekwa' })
    expect(within(list).getByText('TT-55')).toBeInTheDocument()
    expect(within(list).queryByRole('button', { name: 'Batilisha' })).toBeNull()
  })

  it('voids a remittance with a reason', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'banking.manage': null }),
      'GET /api/v1/remittances/outstanding': () => json(200, owed()),
      'GET /api/v1/remittances': () => json(200, [sent()]),
      'GET /api/v1/bank-accounts': () => json(200, []),
      'POST /api/v1/remittances/7/void': () => problem(422, 'PERIOD_CLOSED'),
    })
    renderApp('/remittances')

    const list = await screen.findByRole('table', { name: 'Fedha zilizopelekwa' })
    await user.click(within(list).getByRole('button', { name: 'Batilisha' }))
    const dialog = screen.getByRole('dialog', { name: 'Batilisha malipo ya 400,000.00' })
    await user.type(within(dialog).getByRole('textbox'), 'Kiasi kilikosewa')
    await user.click(within(dialog).getByRole('button', { name: 'Batilisha' }))
    expect(await within(dialog).findByRole('alert')).toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/remittances/7/void')[0].json()
    expect(body).toEqual({ reason: 'Kiasi kilikosewa' })
  })

  it('shows the year statement by month and by fund', async () => {
    mockApi({
      ...session({ 'reports.financial': null }),
      'GET /api/v1/reports/remittance': () =>
        json(200, {
          year: 2026,
          months: Array.from({ length: 12 }, (_, i) => ({
            month: i + 1,
            owed: i === 10 ? '558000.00' : '0.00',
            remitted: i === 10 ? '458000.00' : '0.00',
            outstanding: i === 10 ? '100000.00' : '0.00',
          })),
          funds: owed().funds,
          owed: '558000.00',
          remitted: '458000.00',
          outstanding: '100000.00',
          earlier_outstanding: '0.00',
          remittances: [sent()],
        }),
    })
    renderApp('/reports/remittance')

    const byMonth = await screen.findByRole('table', { name: 'Kwa mwezi' })
    expect(within(byMonth).getAllByRole('row')).toHaveLength(14) // heading, 12 months, total
    expect(within(byMonth).getByRole('row', { name: /Novemba 2026/ })).toHaveTextContent(
      '100,000.00',
    )
    expect(screen.getByRole('table', { name: 'Kwa mfuko' })).toHaveTextContent('Zaka')
    expect(screen.getByRole('button', { name: 'Pakua Excel' })).toBeEnabled()
  })
})

describe('Bank balances', () => {
  it('compares the statements with the books and records a balance', async () => {
    const user = userEvent.setup()
    const side = (fund_type: 'CONFERENCE' | 'LOCAL', difference: string) => ({
      fund_type,
      book: '100000.00',
      bank: (100000 + Number(difference)).toFixed(2),
      difference,
      missing: fund_type === 'LOCAL' ? 1 : 0,
      accounts: [
        {
          bank_account_id: fund_type === 'LOCAL' ? 3 : 4,
          name: fund_type === 'LOCAL' ? 'NMB Mahalia' : 'CRDB Amana',
          institution: 'Benki',
          as_of_date: fund_type === 'LOCAL' ? null : '2026-11-30',
          balance: fund_type === 'LOCAL' ? null : (100000 + Number(difference)).toFixed(2),
        },
      ],
    })
    const api = mockApi({
      ...session({ 'banking.manage': null }),
      'GET /api/v1/bank-balances/reconciliation': () =>
        json(200, {
          as_of: '2026-12-09',
          conference: side('CONFERENCE', '0.00'),
          local: side('LOCAL', '-100000.00'),
        }),
      'GET /api/v1/bank-balances': () => json(200, { items: [], total: 0, page: 1, page_size: 20 }),
      'GET /api/v1/bank-accounts': () =>
        json(200, [
          {
            id: 3,
            name: 'NMB Mahalia',
            institution: 'Benki',
            account_type: 'BANK',
            fund_type: 'LOCAL',
            account_last4: null,
            is_active: true,
          },
        ]),
      'POST /api/v1/bank-balances': () =>
        json(200, {
          id: 9,
          bank_account_id: 3,
          bank_account_name: 'NMB Mahalia',
          institution: 'Benki',
          fund_type: 'LOCAL',
          as_of_date: '2026-11-30',
          balance: '-1200.50',
          statement_ref: null,
          created_by_name: 'Mweka Hazina',
          created_at: '2026-12-09T08:00:00Z',
        }),
    })
    renderApp('/bank-balances')

    const local = await screen.findByRole('region', { name: 'Kanisa mahalia' })
    expect(within(local).getByTestId('difference-LOCAL')).toHaveTextContent('-100,000.00')
    expect(within(local).getByText('Akaunti 1 haina salio lililoandikwa.')).toBeInTheDocument()
    const trust = screen.getByRole('region', { name: 'Konferensi (fedha za amana)' })
    expect(within(trust).getByTestId('difference-CONFERENCE')).toHaveTextContent('0.00')

    const form = screen.getByRole('form', { name: 'Andika salio la taarifa ya benki' })
    await user.selectOptions(within(form).getByLabelText('Akaunti'), '3')
    await user.type(within(form).getByLabelText('Salio (TSh)'), 'abc')
    await user.click(within(form).getByRole('button', { name: 'Hifadhi salio' }))
    expect(
      within(form).getByText('Andika kiasi (kinaweza kuwa hasi), desimali 2 tu'),
    ).toBeInTheDocument()
    const amount = within(form).getByLabelText('Salio (TSh)')
    await user.clear(amount)
    await user.type(amount, '-1,200.5')
    await user.click(within(form).getByRole('button', { name: 'Hifadhi salio' }))
    expect(await within(form).findByText('Salio limehifadhiwa.')).toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/bank-balances')[0].json()
    expect(body).toMatchObject({ bank_account_id: 3, balance: '-1200.50', statement_ref: null })
  })
})
