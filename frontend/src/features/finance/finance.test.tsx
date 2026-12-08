import { cleanup, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'

type Permissions = Record<string, number[] | null>
const TREASURER: Permissions = { 'finance.config': null, 'banking.manage': null }
const PASTOR: Permissions = { 'finance.config_approve': null }

function session(permissions: Permissions, id = 1) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ id, permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

function fund(id: number, code: string, name: string, type: 'CONFERENCE' | 'LOCAL') {
  return {
    id,
    code,
    name_sw: name,
    name_en: name,
    fund_type: type,
    department_id: null,
    display_order: 0,
    is_active: true,
  } satisfies Schemas['FundAccountOut']
}

const FUNDS = [
  fund(1, 'C_SADAKA_58', 'Sadaka Konferensi', 'CONFERENCE'),
  fund(2, 'L_SADAKA_42', 'Sadaka Mahalia', 'LOCAL'),
]

function rule(f: Schemas['FundAccountOut'], pct: string, rest: boolean): Schemas['RuleOut'] {
  return {
    id: f.id,
    fund_account_id: f.id,
    fund_code: f.code,
    fund_name_sw: f.name_sw,
    fund_name_en: f.name_en,
    fund_type: f.fund_type,
    percentage: pct,
    receives_remainder: rest,
    effective_from: '2000-01-01',
    effective_to: null,
  }
}

const CURRENT = [rule(FUNDS[0], '58.00', false), rule(FUNDS[1], '42.00', true)]

const CATEGORY: Schemas['IncomeCategoryOut'] = {
  id: 2,
  code: 'SADAKA_PAMOJA',
  name_sw: 'Sadaka ya Pamoja',
  name_en: 'Combined Offering',
  grid_group: 'CONFERENCE',
  display_order: 2,
  is_active: true,
  current_rules: CURRENT,
  pending_proposal_id: null,
}

function proposal(overrides: Partial<Schemas['ProposalOut']> = {}): Schemas['ProposalOut'] {
  return {
    id: 9,
    income_category_id: 2,
    category_code: 'SADAKA_PAMOJA',
    category_name_sw: 'Sadaka ya Pamoja',
    category_name_en: 'Combined Offering',
    effective_from: '2027-01-02',
    reason: 'Uamuzi wa Konferensi',
    status: 'PENDING',
    proposed_by: 5,
    proposed_by_name: 'Mhazini',
    created_at: '2026-12-08T08:00:00Z',
    decided_by_name: null,
    decided_at: null,
    decision_note: null,
    lines: [{ ...rule(FUNDS[0], '60.00', false) }, { ...rule(FUNDS[1], '40.00', true) }],
    current_rules: CURRENT,
    ...overrides,
  }
}

describe('navigation', () => {
  it('shows the treasurer the finance set-up and the pastor only split approvals', async () => {
    mockApi(session(TREASURER))
    renderApp('/')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    for (const name of [
      'Aina za mapato',
      'Mifuko ya fedha',
      'Idhini ya mgawanyo',
      'Akaunti za benki',
    ]) {
      expect(within(nav).getByRole('link', { name })).toBeInTheDocument()
    }
    cleanup()

    mockApi(session(PASTOR))
    renderApp('/')
    const pastorNav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    expect(within(pastorNav).getByRole('link', { name: 'Idhini ya mgawanyo' })).toBeInTheDocument()
    expect(
      within(pastorNav).queryByRole('link', { name: 'Aina za mapato' }),
    ).not.toBeInTheDocument()
  })
})

describe('income categories', () => {
  it('lists categories by receipt section with their current split', async () => {
    mockApi({
      ...session(TREASURER),
      'GET /api/v1/income-categories': () =>
        json(200, [
          CATEGORY,
          {
            ...CATEGORY,
            id: 3,
            code: 'KWAYA',
            name_sw: 'Kwaya',
            grid_group: 'LOCAL',
            current_rules: [],
            pending_proposal_id: 4,
          },
        ]),
    })
    renderApp('/finance/categories')
    expect(await screen.findByRole('link', { name: 'Sadaka ya Pamoja' })).toBeInTheDocument()
    expect(screen.getByText('58%')).toBeInTheDocument()
    expect(screen.getByText('Bado haina mgawanyo: risiti haziwezi kuitumia')).toBeInTheDocument()
    expect(screen.getByText('Inasubiri idhini')).toBeInTheDocument()
  })
})

describe('proposing a split', () => {
  function categoryRoutes() {
    return {
      ...session(TREASURER),
      'GET /api/v1/income-categories/2/allocation-rules': () =>
        json(200, { category: CATEGORY, rules: CURRENT, proposals: [] }),
      'GET /api/v1/fund-accounts': () => json(200, FUNDS),
    }
  }

  it('starts from the current split and checks the total before sending', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...categoryRoutes(),
      'POST /api/v1/income-categories/2/allocation-rule-proposals': () => json(201, proposal()),
    })
    renderApp('/finance/categories/2')
    await user.click(await screen.findByRole('button', { name: 'Pendekeza mgawanyo mpya' }))
    const dialog = screen.getByRole('dialog', { name: 'Pendekeza mgawanyo mpya' })
    const first = within(dialog).getByLabelText('% 1')
    expect(first).toHaveValue('58')
    await waitFor(() => expect(within(dialog).getByLabelText('Mfuko 1')).toHaveValue('1'))

    await user.clear(first)
    await user.type(first, '60')
    expect(within(dialog).getByText('Jumla: 102%')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Sababu'), 'Uamuzi wa Konferensi')
    await user.click(within(dialog).getByRole('button', { name: 'Tuma kwa idhini' }))
    expect(
      await within(dialog).findByText('Asilimia lazima zijumlishe 100 kamili'),
    ).toBeInTheDocument()
    expect(api.callsTo('POST /api/v1/income-categories/2/allocation-rule-proposals')).toHaveLength(
      0,
    )

    const second = within(dialog).getByLabelText('% 2')
    await user.clear(second)
    await user.type(second, '40')
    await user.clear(within(dialog).getByLabelText('Unaanza tarehe'))
    await user.type(within(dialog).getByLabelText('Unaanza tarehe'), '2027-01-02')
    await user.click(within(dialog).getByRole('button', { name: 'Tuma kwa idhini' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(
      await api.callsTo('POST /api/v1/income-categories/2/allocation-rule-proposals')[0].json(),
    ).toEqual({
      effective_from: '2027-01-02',
      reason: 'Uamuzi wa Konferensi',
      lines: [
        { fund_account_id: 1, percentage: '60.00', receives_remainder: false },
        { fund_account_id: 2, percentage: '40.00', receives_remainder: true },
      ],
    })
  })

  it('shows why the server refused the date', async () => {
    const user = userEvent.setup()
    mockApi({
      ...categoryRoutes(),
      'POST /api/v1/income-categories/2/allocation-rule-proposals': () =>
        problem(422, 'EFFECTIVE_FROM_BEFORE_RECEIPTS'),
    })
    renderApp('/finance/categories/2')
    await user.click(await screen.findByRole('button', { name: 'Pendekeza mgawanyo mpya' }))
    const dialog = screen.getByRole('dialog')
    await waitFor(() => expect(within(dialog).getByLabelText('Mfuko 1')).toHaveValue('1'))
    await user.type(within(dialog).getByLabelText('Sababu'), 'Marekebisho')
    await user.click(within(dialog).getByRole('button', { name: 'Tuma kwa idhini' }))
    expect(
      await within(dialog).findByText(/Kuna risiti za aina hii tarehe hiyo/),
    ).toBeInTheDocument()
  })
})

describe('approving a split', () => {
  it('lets the pastor approve, comparing current and proposed', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(PASTOR, 7),
      'GET /api/v1/allocation-rule-proposals': () => json(200, [proposal()]),
      'POST /api/v1/allocation-rule-proposals/9/approve': () =>
        json(200, proposal({ status: 'APPROVED' })),
    })
    renderApp('/finance/proposals')
    const card = await screen.findByRole('article', {
      name: 'Badiliko la mgawanyo wa Sadaka ya Pamoja',
    })
    expect(within(card).getByText('58%')).toBeInTheDocument()
    expect(within(card).getByText('60%')).toBeInTheDocument()
    expect(within(card).queryByRole('button', { name: 'Ondoa pendekezo' })).not.toBeInTheDocument()

    await user.click(within(card).getByRole('button', { name: 'Idhinisha' }))
    const dialog = screen.getByRole('dialog', { name: 'Idhinisha' })
    expect(within(dialog).getByText(/Kuanzia 02\/01\/2027/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Idhinisha' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(await api.callsTo('POST /api/v1/allocation-rule-proposals/9/approve')[0].json()).toEqual(
      {
        note: null,
      },
    )
  })

  it('needs a reason to reject', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(PASTOR, 7),
      'GET /api/v1/allocation-rule-proposals': () => json(200, [proposal()]),
      'POST /api/v1/allocation-rule-proposals/9/reject': () =>
        json(200, proposal({ status: 'REJECTED' })),
    })
    renderApp('/finance/proposals')
    await user.click(await screen.findByRole('button', { name: 'Kataa' }))
    const dialog = screen.getByRole('dialog', { name: 'Kataa' })
    await user.click(within(dialog).getByRole('button', { name: 'Kataa' }))
    expect(within(dialog).getByText('Inahitajika')).toBeInTheDocument()
    expect(api.callsTo('POST /api/v1/allocation-rule-proposals/9/reject')).toHaveLength(0)

    await user.type(within(dialog).getByLabelText('Kwa nini linakataliwa?'), 'Asilimia si sahihi')
    await user.click(within(dialog).getByRole('button', { name: 'Kataa' }))
    await waitFor(() =>
      expect(api.callsTo('POST /api/v1/allocation-rule-proposals/9/reject')).toHaveLength(1),
    )
    expect(await api.callsTo('POST /api/v1/allocation-rule-proposals/9/reject')[0].json()).toEqual({
      note: 'Asilimia si sahihi',
    })
  })

  it('does not offer approval to the person who proposed the change', async () => {
    mockApi({
      ...session({ ...TREASURER, ...PASTOR }, 5),
      'GET /api/v1/allocation-rule-proposals': () => json(200, [proposal()]),
    })
    renderApp('/finance/proposals')
    expect(
      await screen.findByText(
        'Wewe ndiye uliyependekeza badiliko hili, hivyo mtu mwingine aliidhinishe.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Idhinisha' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ondoa pendekezo' })).toBeInTheDocument()
  })
})

describe('bank accounts', () => {
  it('keeps only the last four digits', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(TREASURER),
      'GET /api/v1/bank-accounts': () => json(200, []),
      'POST /api/v1/bank-accounts': () =>
        json(201, {
          id: 1,
          name: 'Akaunti ya Kanisa',
          institution: 'Benki',
          account_type: 'BANK',
          account_no_last4: '1234',
          fund_type: 'LOCAL',
          is_active: true,
        }),
    })
    renderApp('/finance/bank-accounts')
    await user.click(await screen.findByRole('button', { name: 'Akaunti mpya' }))
    const dialog = screen.getByRole('dialog', { name: 'Akaunti mpya' })
    await user.type(within(dialog).getByLabelText('Jina'), 'Akaunti ya Kanisa')
    await user.type(within(dialog).getByLabelText('Benki au mtoa huduma'), 'Benki')
    await user.selectOptions(within(dialog).getByLabelText('Aina ya akaunti'), 'BANK')
    await user.selectOptions(within(dialog).getByLabelText('Aina ya mfuko'), 'LOCAL')
    await user.type(within(dialog).getByLabelText(/Tarakimu 4 za mwisho/), '12a')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    expect(await within(dialog).findByText('Tarakimu 4 kamili')).toBeInTheDocument()

    const last4 = within(dialog).getByLabelText(/Tarakimu 4 za mwisho/)
    await user.clear(last4)
    await user.type(last4, '1234')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(await api.callsTo('POST /api/v1/bank-accounts')[0].json()).toEqual({
      name: 'Akaunti ya Kanisa',
      institution: 'Benki',
      account_no_last4: '1234',
      account_type: 'BANK',
      fund_type: 'LOCAL',
    })
  })
})
