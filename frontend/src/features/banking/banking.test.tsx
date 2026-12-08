import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'
import { monthRange, toCents } from './api'

type Permissions = Record<string, number[] | null>
const ASSISTANT: Permissions = { 'banking.manage': null, 'receipts.write': null }
const PASTOR: Permissions = { 'giving.read': null }

function session(permissions: Permissions) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

const TRUST_ACCOUNT: Schemas['BankAccountOut'] = {
  id: 3,
  name: 'Amana CRDB',
  institution: 'CRDB',
  account_type: 'BANK',
  account_no_last4: '1234',
  fund_type: 'CONFERENCE',
  is_active: true,
}

function banking(collected: string, banked: string): Schemas['Banking'] {
  const difference = (Number(collected) - Number(banked)).toFixed(2)
  return { collected, banked, difference }
}

function unbanked(overrides: Partial<Schemas['BatchBanking']> = {}): Schemas['BatchBanking'] {
  return {
    batch_id: 5,
    week_ending_date: '2026-12-05',
    batch_type: 'SABBATH',
    description: null,
    status: 'POSTED',
    conference: banking('5800.00', '0.00'),
    local: banking('4200.00', '0.00'),
    ...overrides,
  }
}

function deposit(overrides: Partial<Schemas['DepositOut']> = {}): Schemas['DepositOut'] {
  return {
    id: 11,
    bank_account_id: 3,
    bank_account_name: 'Amana CRDB',
    institution: 'CRDB',
    fund_type: 'CONFERENCE',
    deposit_date: '2026-12-07',
    amount: '5800.00',
    slip_no: 'SL-778',
    deposited_by: 'Baraka Mushi',
    notes: null,
    status: 'ACTIVE',
    void_reason: null,
    voided_by_name: null,
    voided_at: null,
    created_by_name: 'Mweka Hazina Msaidizi',
    created_at: '2026-12-07T09:00:00Z',
    batches: [
      {
        batch_id: 5,
        week_ending_date: '2026-12-05',
        batch_type: 'SABBATH',
        description: null,
        amount: '5800.00',
      },
    ],
    ...overrides,
  }
}

const page = (items: Schemas['DepositOut'][]) =>
  json(200, { items, total: items.length, page: 1, page_size: 25 })

describe('helpers', () => {
  it('gives the first and last day of a month', () => {
    expect(monthRange('2026-02')).toEqual(['2026-02-01', '2026-02-28'])
    expect(monthRange('2028-02')).toEqual(['2028-02-01', '2028-02-29'])
    expect(monthRange('2026-12')).toEqual(['2026-12-01', '2026-12-31'])
  })

  it('reads amounts as cents', () => {
    expect(toCents('1,500.5')).toBe(150050)
    expect(toCents('5800')).toBe(580000)
    expect(toCents('12.345')).toBeNull()
    expect(toCents('abc')).toBeNull()
  })
})

describe('bank deposits', () => {
  it('lists deposits and records a new one against a batch', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(ASSISTANT),
      'GET /api/v1/deposits': [() => page([]), () => page([deposit()])],
      'GET /api/v1/bank-accounts': () => json(200, [TRUST_ACCOUNT]),
      'GET /api/v1/deposits/unbanked': () =>
        json(200, [unbanked(), unbanked({ batch_id: 6, description: 'Kambi' })]),
      'POST /api/v1/deposits': () => json(201, deposit()),
    })
    renderApp('/deposits')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).getByRole('link', { name: 'Zilizopelekwa benki' })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: 'Makusanyo na benki' })).toBeInTheDocument()
    expect(await screen.findByText('Bado hakuna fedha zilizopelekwa benki.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Andika amana' }))
    const dialog = screen.getByRole('dialog', { name: 'Andika amana' })
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi amana' }))
    expect(within(dialog).getByText('Inahitajika')).toBeInTheDocument()

    await user.selectOptions(within(dialog).getByLabelText('Akaunti'), '3')
    const first = await within(dialog).findByRole('checkbox', { name: /05\/12\/2026 Sabato/ })
    expect(within(dialog).getAllByText('Kilichobaki: 5,800.00')).toHaveLength(2)
    await user.click(first)
    const amount = within(dialog).getByLabelText('Kiasi kutoka kundi la 05/12/2026')
    expect(amount).toHaveValue('5800.00')
    await user.type(within(dialog).getByLabelText('Namba ya stakabadhi'), 'SL-778')

    // The slip total is typed from the paper and must match the batch amounts.
    await user.type(within(dialog).getByLabelText('Jumla ya stakabadhi'), '5,900')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi amana' }))
    expect(
      within(dialog).getByText('Jumla ya stakabadhi na viasi vya makundi havilingani.'),
    ).toBeInTheDocument()
    expect(api.callsTo('POST /api/v1/deposits')).toHaveLength(0)

    await user.clear(amount)
    await user.type(amount, '6000')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi amana' }))
    expect(
      within(dialog).getByText('Kiasi kimoja ni zaidi ya kilichobaki kwenye kundi lake.'),
    ).toBeInTheDocument()

    await user.clear(amount)
    await user.type(amount, '5800')
    const total = within(dialog).getByLabelText('Jumla ya stakabadhi')
    await user.clear(total)
    await user.type(total, '5,800')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi amana' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const sent = (await api.callsTo('POST /api/v1/deposits')[0].json()) as Record<string, unknown>
    expect(sent).toMatchObject({
      bank_account_id: 3,
      amount: '5800.00',
      slip_no: 'SL-778',
      deposited_by: null,
      batches: [{ batch_id: 5, amount: '5800.00' }],
    })
    expect(await screen.findByText('SL-778')).toBeInTheDocument()
    expect(api.callsTo('GET /api/v1/deposits/unbanked')[0].url).toContain('fund_type=CONFERENCE')
  })

  it('shows the server refusal', async () => {
    const user = userEvent.setup()
    mockApi({
      ...session(ASSISTANT),
      'GET /api/v1/deposits': () => page([]),
      'GET /api/v1/bank-accounts': () => json(200, [TRUST_ACCOUNT]),
      'GET /api/v1/deposits/unbanked': () => json(200, [unbanked()]),
      'POST /api/v1/deposits': () => problem(409, 'DEPOSIT_SLIP_TAKEN'),
    })
    renderApp('/deposits')
    await user.click(await screen.findByRole('button', { name: 'Andika amana' }))
    const dialog = screen.getByRole('dialog')
    await user.selectOptions(within(dialog).getByLabelText('Akaunti'), '3')
    await user.click(await within(dialog).findByRole('checkbox'))
    await user.type(within(dialog).getByLabelText('Jumla ya stakabadhi'), '5800')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi amana' }))
    expect(
      await within(dialog).findByText('Namba hii ya stakabadhi imeshaandikwa kwa akaunti hii.'),
    ).toBeInTheDocument()
  })

  it('voids a deposit with a reason', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(ASSISTANT),
      'GET /api/v1/deposits': [
        () => page([deposit()]),
        () =>
          page([
            deposit({ status: 'VOID', void_reason: 'Slip ilikosewa', voided_by_name: 'Neema' }),
          ]),
      ],
      'POST /api/v1/deposits/11/void': () => json(200, deposit({ status: 'VOID' })),
    })
    renderApp('/deposits')
    await user.click(await screen.findByRole('button', { name: 'Batilisha' }))
    const dialog = screen.getByRole('dialog', { name: 'Batilisha amana' })
    expect(within(dialog).getByText(/5,800.00 kwenda Amana CRDB/)).toBeInTheDocument()
    await user.type(within(dialog).getByRole('textbox'), 'Slip ilikosewa')
    await user.click(within(dialog).getByRole('button', { name: 'Batilisha' }))
    expect(await screen.findByText('Imebatilishwa (Neema)')).toBeInTheDocument()
    const sent = (await api.callsTo('POST /api/v1/deposits/11/void')[0].json()) as unknown
    expect(sent).toEqual({ reason: 'Slip ilikosewa' })
  })

  it('is read-only for the pastor and hidden from others', async () => {
    mockApi({ ...session(PASTOR), 'GET /api/v1/deposits': () => page([deposit()]) })
    renderApp('/deposits')
    expect(await screen.findByText('SL-778')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Andika amana' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Batilisha' })).not.toBeInTheDocument()
  })

  it('is not in the menu without banking or giving permissions', async () => {
    mockApi(session({ 'members.read': null }))
    renderApp('/')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).queryByRole('link', { name: 'Zilizopelekwa benki' })).not.toBeInTheDocument()
  })
})

describe('collected vs banked', () => {
  it('shows each week and batch with the difference, trust and local apart', async () => {
    const user = userEvent.setup()
    const report: Schemas['CollectedVsBanked'] = {
      from_date: '2026-11-01',
      to_date: '2026-11-30',
      batches: [unbanked({ conference: banking('5800.00', '5000.00') })],
      weeks: [
        {
          week_ending_date: '2026-12-05',
          conference: banking('5800.00', '5000.00'),
          local: banking('4200.00', '0.00'),
        },
      ],
      conference: banking('5800.00', '5000.00'),
      local: banking('4200.00', '0.00'),
    }
    const api = mockApi({
      ...session(PASTOR),
      'GET /api/v1/banking/collected-vs-banked': () => json(200, report),
    })
    renderApp('/banking')
    const month = await screen.findByLabelText('Mwezi')
    await user.clear(month)
    await user.type(month, '2026-11')
    await waitFor(() =>
      expect(
        api
          .callsTo('GET /api/v1/banking/collected-vs-banked')
          .some((r) => r.url.includes('from_date=2026-11-01&to_date=2026-11-30')),
      ).toBe(true),
    )
    const [weeks, batches] = await screen.findAllByRole('table')
    expect(within(weeks).getByRole('columnheader', { name: 'Fedha za Amana (Konferensi)' }))
    const total = within(weeks).getByRole('row', { name: /Jumla ya mwezi/ })
    expect(within(total).getByText('800.00')).toHaveClass('text-red-700')
    expect(within(total).getAllByText('4,200.00')).toHaveLength(2) // collected and difference
    expect(within(batches).getByRole('link', { name: '05/12/2026' })).toHaveAttribute(
      'href',
      '/receipts/5',
    )
  })
})
