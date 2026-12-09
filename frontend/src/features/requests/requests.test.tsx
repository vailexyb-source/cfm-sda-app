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

const KWAYA = 6

function request(overrides: Partial<Schemas['FundRequestDetail']> = {}) {
  return {
    id: 4,
    request_no: 'FR-2026-0004',
    request_date: '2026-12-09',
    department_id: KWAYA,
    department_name_sw: 'Kwaya',
    department_name_en: 'Choir/Music',
    requester_user_id: 9,
    requester_name: 'Yohana Mwimbaji',
    amount_requested: '150000.00',
    purpose: 'Spika mpya',
    needed_by: null,
    status: 'SUBMITTED',
    funds_available: null,
    amount_approved: null,
    amount_disbursed: null,
    amount_received: null,
    amount_spent: null,
    amount_returned: null,
    voucher_id: null,
    voucher_no: null,
    created_at: '2026-12-09T08:00:00Z',
    updated_at: '2026-12-09T08:00:00Z',
    actions: [
      {
        step: 'SUBMIT',
        decision: 'DONE',
        amount: '150000.00',
        comment: null,
        actor_name: 'Yohana Mwimbaji',
        acted_at: '2026-12-09T08:00:00Z',
      },
    ],
    allowed: [],
    context: null,
    ...overrides,
  } satisfies Schemas['FundRequestDetail']
}

describe('Fund requests', () => {
  it('lets a department leader ask only for their own department', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'requests.create': [KWAYA] }),
      'GET /api/v1/fund-requests': () => json(200, { items: [], total: 0, page: 1, page_size: 25 }),
      'GET /api/v1/departments': () =>
        json(200, [
          { id: KWAYA, code: 'KWAYA', name_sw: 'Kwaya', name_en: 'Choir/Music' },
          { id: 12, code: 'AFYA', name_sw: 'Afya', name_en: 'Health' },
        ]),
      'POST /api/v1/fund-requests': () => json(201, request({ allowed: ['cancel'] })),
      'GET /api/v1/fund-requests/4': () => json(200, request({ allowed: ['cancel'] })),
    })
    renderApp('/fund-requests')

    expect(await screen.findByText('Hakuna kinachokusubiri.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Ombi jipya la fedha' }))
    const dialog = screen.getByRole('dialog', { name: 'Ombi jipya la fedha' })
    const department = within(dialog).getByLabelText('Idara')
    expect(
      within(department)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['— Chagua —', 'Kwaya'])
    expect(within(dialog).queryByLabelText('Mwombaji')).not.toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Tuma ombi' }))
    expect(within(dialog).getAllByText('Inahitajika')).toHaveLength(2)

    await user.selectOptions(department, 'Kwaya')
    await user.type(within(dialog).getByLabelText('Kiasi kinachoombwa (TSh)'), '150,000')
    await user.type(within(dialog).getByLabelText('Madhumuni'), 'Spika mpya')
    await user.click(within(dialog).getByRole('button', { name: 'Tuma ombi' }))
    expect(await screen.findByRole('heading', { name: 'Ombi la fedha FR-2026-0004' })).toBeVisible()
    const body = await api.callsTo('POST /api/v1/fund-requests')[0].json()
    expect(body).toMatchObject({ department_id: KWAYA, amount_requested: '150000.00' })
    expect(screen.getByRole('button', { name: 'Ondoa ombi' })).toBeInTheDocument()
  })

  it('shows the treasurer the fund balances and records the funds check', async () => {
    const user = userEvent.setup()
    const context = {
      local_funds: [
        {
          fund_account_id: 5,
          code: 'L_KWAYA',
          name_sw: 'Kwaya',
          name_en: 'Choir',
          department_id: KWAYA,
          balance: '80000.00',
        },
      ],
      local_total: '80000.00',
      fiscal_year_start: '2026-01-01',
      department_spent: '0.00',
      department_budget: '300000.00',
      budget_left: '300000.00',
    }
    const api = mockApi({
      ...session({ 'requests.funds_check': null }),
      'GET /api/v1/fund-requests/4': () =>
        json(200, request({ status: 'DEPT_APPROVED', allowed: ['funds_check'], context })),
      'POST /api/v1/fund-requests/4/funds-check': () =>
        json(200, request({ status: 'FUNDS_UNAVAILABLE', funds_available: false, context })),
    })
    renderApp('/fund-requests/4')

    const funds = await screen.findByRole('region', {
      name: 'Salio la mifuko ya kanisa mahalia',
    })
    expect(within(funds).getAllByText('80,000.00')).toHaveLength(2)
    await user.click(screen.getByRole('button', { name: 'Hakiki fedha' }))
    const dialog = screen.getByRole('dialog', { name: 'Hakiki fedha' })
    expect(within(dialog).getByText('Je, fedha ya 150,000.00 ipo?')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Fedha haipo' }))
    expect(await screen.findByText('Fedha haipo bado')).toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/fund-requests/4/funds-check')[0].json()
    expect(body).toEqual({ available: false, comment: null })
  })

  it('stops an approval above the amount requested and shows server refusals', async () => {
    const user = userEvent.setup()
    mockApi({
      ...session({ 'requests.approve_final': null }),
      'GET /api/v1/fund-requests/4': () =>
        json(200, request({ status: 'FUNDS_CONFIRMED', allowed: ['final_approve'] })),
      'POST /api/v1/fund-requests/4/final-approve': () =>
        problem(422, 'CONSECUTIVE_STEP_FORBIDDEN'),
    })
    renderApp('/fund-requests/4')

    await user.click(await screen.findByRole('button', { name: 'Idhinisha kiasi' }))
    const dialog = screen.getByRole('dialog', { name: 'Idhinisha kiasi' })
    const amount = within(dialog).getByLabelText('Kiasi kilichoidhinishwa (TSh)')
    await user.clear(amount)
    await user.type(amount, '150000.01')
    await user.click(within(dialog).getByRole('button', { name: 'Idhinisha kiasi' }))
    expect(
      within(dialog).getByText('Kiasi kilichoidhinishwa hakiwezi kuzidi kiasi kilichoombwa.'),
    ).toBeInTheDocument()
    await user.clear(amount)
    await user.type(amount, '100000')
    await user.click(within(dialog).getByRole('button', { name: 'Idhinisha kiasi' }))
    expect(
      await within(dialog).findByText(
        'Ulifanya hatua iliyotangulia: mtu mwingine ndiye afanye hii.',
      ),
    ).toBeInTheDocument()
  })

  it('pays an approved request from a local fund, then the applicant accounts for it', async () => {
    const user = userEvent.setup()
    const approved = request({
      status: 'APPROVED',
      amount_approved: '120000.00',
      allowed: ['disburse'],
    })
    const api = mockApi({
      ...session({ 'vouchers.write': null }),
      'GET /api/v1/fund-requests/4': () => json(200, approved),
      'GET /api/v1/fund-accounts': () =>
        json(200, [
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
            code: 'L_KWAYA',
            name_sw: 'Kwaya',
            name_en: 'Choir',
            fund_type: 'LOCAL',
            department_id: KWAYA,
          },
        ]),
      'GET /api/v1/bank-accounts': () => json(200, []),
      'POST /api/v1/fund-requests/4/disburse': () =>
        json(
          200,
          request({
            status: 'DISBURSED',
            amount_approved: '120000.00',
            amount_disbursed: '100000.00',
            voucher_id: 31,
            voucher_no: 'PV-2026-0031',
            allowed: ['acknowledge'],
          }),
        ),
    })
    renderApp('/fund-requests/4')

    await user.click(await screen.findByRole('button', { name: 'Lipa' }))
    const dialog = screen.getByRole('dialog', { name: 'Lipa' })
    const fund = within(dialog).getByLabelText('Inalipwa kutoka mfuko')
    // Only local funds can pay (BRL-06).
    expect(within(fund).queryByRole('option', { name: 'Sadaka 58%' })).toBeNull()
    const amount = within(dialog).getByLabelText('Kiasi kinacholipwa (TSh)')
    await user.clear(amount)
    await user.type(amount, '130000')
    await user.click(within(dialog).getByRole('button', { name: 'Lipa' }))
    expect(
      within(dialog).getByText('Kiasi kinacholipwa hakiwezi kuzidi kilichoidhinishwa.'),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('Inahitajika')).toBeInTheDocument()
    await user.clear(amount)
    await user.type(amount, '100000')
    await user.selectOptions(fund, '5')
    await user.click(within(dialog).getByRole('button', { name: 'Lipa' }))
    expect(await screen.findByRole('link', { name: 'PV-2026-0031' })).toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/fund-requests/4/disburse')[0].json()
    expect(body).toMatchObject({
      amount: '100000.00',
      fund_account_id: 5,
      payment_method: 'CASH',
      bank_account_id: null,
      payee: 'Yohana Mwimbaji',
    })
  })

  it('works out what comes back to the fund when the money is accounted for', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'requests.create': [KWAYA] }),
      'GET /api/v1/fund-requests/4': () =>
        json(
          200,
          request({
            status: 'RECEIVED',
            amount_approved: '120000.00',
            amount_disbursed: '100000.00',
            amount_received: '100000.00',
            allowed: ['retire'],
          }),
        ),
      'POST /api/v1/fund-requests/4/retire': () =>
        json(
          200,
          request({ status: 'RETIRED', amount_spent: '85000.00', amount_returned: '15000.00' }),
        ),
    })
    renderApp('/fund-requests/4')

    await user.click(await screen.findByRole('button', { name: 'Toa hesabu' }))
    const dialog = screen.getByRole('dialog', { name: 'Toa hesabu' })
    const spent = within(dialog).getByLabelText('Kiasi kilichotumika (TSh)')
    await user.clear(spent)
    await user.type(spent, '85000')
    expect(within(dialog).getByTestId('amount-returned')).toHaveTextContent('15,000.00')
    await user.click(within(dialog).getByRole('button', { name: 'Toa hesabu' }))
    expect(await screen.findByText('85,000.00')).toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/fund-requests/4/retire')[0].json()
    expect(body).toEqual({ amount_spent: '85000.00', amount_returned: '15000.00', comment: null })
  })
})
