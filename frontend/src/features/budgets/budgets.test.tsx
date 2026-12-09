import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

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

const FUNDS = [
  { id: 1, code: 'C_ZAKA', name_sw: 'Zaka', name_en: 'Tithe', fund_type: 'CONFERENCE' },
  { id: 3, code: 'C_MAKAMBI', name_sw: 'Makambi', name_en: 'Camp', fund_type: 'CONFERENCE' },
  {
    id: 5,
    code: 'L_SADAKA_42',
    name_sw: 'Sadaka 42%',
    name_en: 'Offering 42%',
    fund_type: 'LOCAL',
  },
].map((f) => ({ ...f, department_id: null, is_active: true, display_order: f.id }))

const DEPARTMENTS = [{ id: 6, code: 'KWAYA', name_sw: 'Kwaya', name_en: 'Choir' }]

function budget(overrides: Partial<Schemas['BudgetDetail']> = {}) {
  return {
    id: 2,
    fiscal_year: 2027,
    revision_no: 0,
    status: 'DRAFT',
    board_minute_ref: null,
    approved_by_name: null,
    approved_at: null,
    notes: null,
    created_by_name: 'Mweka Hazina',
    created_at: '2026-12-09T08:00:00Z',
    conference_income: '0.00',
    local_income: '0.00',
    expense: '0.00',
    allowed: [],
    lines: [],
    ...overrides,
  } satisfies Schemas['BudgetDetail']
}

function line(overrides: Partial<Schemas['BudgetLineOut']>): Schemas['BudgetLineOut'] {
  return {
    id: 1,
    line_type: 'INCOME',
    fund_account_id: null,
    fund_code: null,
    fund_type: null,
    department_id: null,
    department_code: null,
    name_sw: '',
    name_en: '',
    label: null,
    amount: '0.00',
    formula: null,
    ...overrides,
  }
}

describe('Budgets', () => {
  it('lets the treasurer fill a draft with a formula line and saves the lines', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'budgets.manage': null }),
      'GET /api/v1/budgets/2': () => json(200, budget({ allowed: ['edit'] })),
      'GET /api/v1/fund-accounts': () => json(200, FUNDS),
      'GET /api/v1/departments': () => json(200, DEPARTMENTS),
      'PUT /api/v1/budgets/2/lines': () => json(200, budget({ allowed: ['edit'] })),
    })
    renderApp('/budgets/2')

    const conference = await screen.findByRole('region', { name: 'Mapato ya Konferensi (amana)' })
    await user.type(await within(conference).findByLabelText('Kiasi cha Zaka'), '1,000,000')
    await user.type(within(conference).getByLabelText('Fomula ya Makambi'), 'PCT:C_ZAKA:4')
    expect(within(conference).getByText('= 40,000.00')).toBeInTheDocument()
    expect(within(conference).getByLabelText('Kiasi cha Makambi')).toBeDisabled()
    expect(within(conference).getByRole('row', { name: /Jumla/ })).toHaveTextContent('1,040,000.00')
    const local = screen.getByRole('region', { name: 'Mapato ya kanisa mahalia' })
    await user.click(within(local).getByRole('button', { name: /Ongeza mstari/ }))
    await user.type(within(local).getByLabelText('Mapato mengine 1: jina'), 'Harambee')
    await user.type(within(local).getByLabelText('Mapato mengine 1: kiasi'), '50000')
    const spending = screen.getByRole('region', { name: 'Matumizi kwa idara' })
    await user.type(await within(spending).findByLabelText('Kiasi cha Kwaya'), '300000')
    await user.click(screen.getByRole('button', { name: 'Hifadhi rasimu' }))

    expect(await screen.findByText('Imehifadhiwa.')).toBeInTheDocument()
    const body = await api.callsTo('PUT /api/v1/budgets/2/lines')[0].json()
    expect(body.lines).toEqual([
      { line_type: 'INCOME', fund_account_id: 1, amount: '1000000.00' },
      { line_type: 'INCOME', fund_account_id: 3, amount: '0', formula: 'PCT:C_ZAKA:4' },
      { line_type: 'INCOME', label: 'Harambee', amount: '50000.00' },
      { line_type: 'EXPENSE', department_id: 6, amount: '300000.00' },
    ])
  })

  it('has the pastor approve a draft with the board minute', async () => {
    const user = userEvent.setup()
    const lines = [
      line({
        id: 1,
        fund_account_id: 1,
        fund_code: 'C_ZAKA',
        fund_type: 'CONFERENCE',
        name_sw: 'Zaka',
        name_en: 'Tithe',
        amount: '1000000.00',
      }),
      line({
        id: 2,
        line_type: 'EXPENSE',
        department_id: 6,
        department_code: 'KWAYA',
        name_sw: 'Kwaya',
        name_en: 'Choir',
        amount: '300000.00',
      }),
    ]
    const api = mockApi({
      ...session({ 'budgets.approve': null }),
      'GET /api/v1/budgets/2': () =>
        json(
          200,
          budget({
            allowed: ['approve'],
            lines,
            conference_income: '1000000.00',
            expense: '300000.00',
          }),
        ),
      'POST /api/v1/budgets/2/approve': () =>
        json(
          200,
          budget({
            status: 'APPROVED',
            lines,
            board_minute_ref: 'Kikao 3/2026',
            approved_by_name: 'Mchungaji',
            approved_at: '2026-12-09T09:00:00Z',
          }),
        ),
    })
    renderApp('/budgets/2')

    expect(await screen.findByRole('region', { name: 'Matumizi kwa idara' })).toHaveTextContent(
      '300,000.00',
    )
    await user.click(screen.getByRole('button', { name: 'Idhinisha bajeti' }))
    const dialog = screen.getByRole('dialog', { name: 'Idhinisha bajeti' })
    await user.click(within(dialog).getByRole('button', { name: 'Idhinisha bajeti' }))
    expect(within(dialog).getByText('Inahitajika')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Kumbukumbu ya kikao cha bodi'), 'Kikao 3/2026')
    await user.click(within(dialog).getByRole('button', { name: 'Idhinisha bajeti' }))
    expect(await screen.findByText(/Imeidhinishwa na Mchungaji/)).toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/budgets/2/approve')[0].json()
    expect(body).toEqual({ board_minute_ref: 'Kikao 3/2026' })
  })

  it('lists budgets and creates a draft for a new year', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session({ 'budgets.manage': null }),
      'GET /api/v1/budgets': () =>
        json(200, [budget({ status: 'APPROVED', fiscal_year: 2026, expense: '900000.00' })]),
      'POST /api/v1/budgets': () => json(201, budget({ id: 9, allowed: ['edit'] })),
      'GET /api/v1/budgets/9': () => json(200, budget({ id: 9, allowed: ['edit'] })),
      'GET /api/v1/fund-accounts': () => json(200, FUNDS),
      'GET /api/v1/departments': () => json(200, DEPARTMENTS),
    })
    renderApp('/budgets')

    expect(await screen.findByRole('link', { name: 'Bajeti 2026' })).toBeInTheDocument()
    expect(screen.getByText('900,000.00')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Bajeti mpya' }))
    const dialog = screen.getByRole('dialog', { name: 'Bajeti mpya' })
    const year = within(dialog).getByLabelText('Mwaka wa fedha')
    await user.clear(year)
    await user.type(year, '2027')
    await user.click(within(dialog).getByRole('button', { name: 'Tengeneza rasimu' }))
    expect(
      await screen.findByRole('heading', { name: 'Bajeti 2027, marekebisho 0' }),
    ).toBeInTheDocument()
    expect(await api.callsTo('POST /api/v1/budgets')[0].json()).toEqual({
      fiscal_year: 2027,
      notes: null,
    })
  })
})
