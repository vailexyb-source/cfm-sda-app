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

const HUDUMA = 8

function voucher(overrides: Partial<Schemas['VoucherOut']> = {}) {
  return {
    id: 31,
    pv_no: 'PV-2026-0031',
    pv_date: '2026-12-08',
    department_id: HUDUMA,
    department_name_sw: 'Huduma',
    department_name_en: 'Services',
    fund_account_id: 5,
    fund_name_sw: 'Sadaka 42%',
    fund_name_en: 'Offering 42%',
    fund_request_id: null,
    request_no: null,
    payee: 'TANESCO',
    description: 'Bili ya umeme',
    amount: '45000.00',
    payment_method: 'CASH',
    payment_ref: null,
    bank_account_id: null,
    bank_account_name: null,
    status: 'DRAFT',
    prepared_by_name: 'Mweka Hazina',
    approved_by_name: null,
    approved_at: null,
    posted_by_name: null,
    posted_at: null,
    void_reason: null,
    voided_by_name: null,
    voided_at: null,
    created_at: '2026-12-08T08:00:00Z',
    allowed: [],
    ...overrides,
  } satisfies Schemas['VoucherOut']
}

const FUNDS = [
  {
    id: 1,
    code: 'C_SADAKA_58',
    name_sw: 'Sadaka 58%',
    name_en: 'Offering 58%',
    fund_type: 'CONFERENCE',
    department_id: null,
  },
  {
    id: 5,
    code: 'L_SADAKA_42',
    name_sw: 'Sadaka 42%',
    name_en: 'Offering 42%',
    fund_type: 'LOCAL',
    department_id: null,
  },
]

describe('Payment vouchers', () => {
  it('lets the treasurer prepare a voucher, which waits for approval', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'vouchers.write': null, 'vouchers.post': null }),
      'GET /api/v1/vouchers': () => json(200, { items: [], total: 0, page: 1, page_size: 25 }),
      'GET /api/v1/departments': () =>
        json(200, [{ id: HUDUMA, code: 'HUDUMA', name_sw: 'Huduma', name_en: 'Services' }]),
      'GET /api/v1/fund-accounts': () => json(200, FUNDS),
      'GET /api/v1/bank-accounts': () => json(200, []),
      'POST /api/v1/vouchers': () => json(201, voucher({ allowed: ['void'] })),
      'GET /api/v1/vouchers/31': () => json(200, voucher({ allowed: ['void'] })),
    })
    renderApp('/vouchers')

    expect(await screen.findByText('Hakuna hati za malipo.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Hati mpya ya malipo' }))
    const dialog = screen.getByRole('dialog', { name: 'Hati mpya ya malipo' })
    await user.click(within(dialog).getByRole('button', { name: 'Andaa hati' }))
    expect(within(dialog).getAllByText('Inahitajika').length).toBeGreaterThanOrEqual(4)

    await user.selectOptions(within(dialog).getByLabelText('Idara'), String(HUDUMA))
    await user.type(within(dialog).getByLabelText('Mlipwaji'), 'TANESCO')
    await user.type(within(dialog).getByLabelText('Kiasi (TSh)'), '45,000')
    await user.type(within(dialog).getByLabelText('Maelezo'), 'Bili ya umeme')
    const fund = within(dialog).getByLabelText('Inalipwa kutoka mfuko')
    expect(within(fund).queryByRole('option', { name: 'Sadaka 58%' })).toBeNull()
    await user.selectOptions(fund, '5')
    await user.click(within(dialog).getByRole('button', { name: 'Andaa hati' }))

    expect(
      await screen.findByRole('heading', { name: 'Hati ya malipo PV-2026-0031' }),
    ).toBeVisible()
    const body = await api.callsTo('POST /api/v1/vouchers')[0].json()
    expect(body).toMatchObject({
      department_id: HUDUMA,
      fund_account_id: 5,
      payee: 'TANESCO',
      amount: '45000.00',
      payment_method: 'CASH',
    })
    expect(screen.getByText('Rasimu')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Idhinisha' })).toBeNull()
  })

  it('posts an approved voucher and shows a refusal for lack of money', async () => {
    const user = userEvent.setup()
    mockApi({
      ...session({ 'vouchers.post': null }),
      'GET /api/v1/vouchers/31': () =>
        json(
          200,
          voucher({ status: 'APPROVED', approved_by_name: 'Mchungaji', allowed: ['post', 'void'] }),
        ),
      'POST /api/v1/vouchers/31/post': () => problem(422, 'INSUFFICIENT_FUNDS'),
    })
    renderApp('/vouchers/31')

    expect(await screen.findByText(/Imeidhinishwa na: Mchungaji/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Chapisha' }))
    expect(
      await screen.findByText('Mfuko hauna fedha za kutosha kwa malipo haya.'),
    ).toBeInTheDocument()
  })

  it('voids a voucher only with a reason', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'vouchers.post': null }),
      'GET /api/v1/vouchers/31': () => json(200, voucher({ status: 'POSTED', allowed: ['void'] })),
      'POST /api/v1/vouchers/31/void': () =>
        json(
          200,
          voucher({
            status: 'VOID',
            voided_by_name: 'Mweka Hazina',
            void_reason: 'Iliingizwa mara mbili',
          }),
        ),
    })
    renderApp('/vouchers/31')

    await user.click(await screen.findByRole('button', { name: 'Batilisha' }))
    const dialog = screen.getByRole('dialog', { name: 'Batilisha' })
    await user.type(within(dialog).getByRole('textbox'), 'Iliingizwa mara mbili')
    await user.click(within(dialog).getByRole('button', { name: 'Batilisha' }))
    expect(await screen.findByText('Imebatilishwa')).toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/vouchers/31/void')[0].json()
    expect(body).toEqual({ reason: 'Iliingizwa mara mbili' })
  })

  it('shows the Matumizi register with totals by department', async () => {
    mockApi({
      ...session({ 'reports.financial': null }),
      'GET /api/v1/reports/expenditure': () =>
        json(200, {
          from_date: '2026-12-01',
          to_date: '2026-12-31',
          vouchers: [voucher({ status: 'POSTED' })],
          by_department: [
            { department_id: HUDUMA, name_sw: 'Huduma', name_en: 'Services', amount: '45000.00' },
          ],
          total: '45000.00',
        }),
    })
    renderApp('/reports/expenditure')

    const table = await screen.findByRole('table', { name: 'Matumizi ya kanisa mahalia' })
    expect(within(table).getByRole('link', { name: 'PV-2026-0031' })).toBeInTheDocument()
    const totals = screen.getByRole('region', { name: 'Kwa idara' })
    expect(within(totals).getByText('Huduma')).toBeInTheDocument()
    expect(screen.getByTestId('expenditure-total')).toHaveTextContent('45,000.00')
    expect(screen.getByRole('button', { name: 'Pakua Excel' })).toBeEnabled()
  })
})
