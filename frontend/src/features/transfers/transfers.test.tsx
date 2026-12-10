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

const CLERK = { 'transfers.manage': null, 'members.read': null, 'members.write': null }

const CHURCH: Schemas['ChurchOut'] = {
  id: 4,
  name: 'Ngarenaro',
  district_name: 'Arusha',
  conference_name: 'NETC',
  address: null,
  phone: null,
  email: null,
}

function transfer(overrides: Partial<Schemas['TransferOut']> = {}): Schemas['TransferOut'] {
  return {
    id: 5,
    direction: 'OUT',
    status: 'REQUESTED',
    member_id: 40,
    member_no: 'MKG-00040',
    member_name: 'Anna Mollel',
    member_status: 'ACTIVE',
    other_church: CHURCH,
    request_date: '2026-12-01',
    reason: null,
    board_vote_date: null,
    board_minute_ref: null,
    letter_no: null,
    letter_date: null,
    completed_date: null,
    close_reason: null,
    notes: null,
    created_at: '2026-12-01T08:00:00Z',
    created_by_name: 'Karani',
    allowed: [],
    ...overrides,
  }
}

function found(...people: { id: number; name: string }[]) {
  return {
    items: people.map((p) => ({
      id: p.id,
      member_no: `MKG-000${p.id}`,
      full_name: p.name,
      first_name: p.name,
      middle_name: null,
      last_name: '',
      gender: 'F',
      phone: null,
      membership_status: 'ACTIVE',
      household: null,
      age: null,
    })),
    total: people.length,
    page: 1,
    page_size: 8,
  }
}

describe('Transfers', () => {
  it('records a transfer out for an active member to a listed church', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/transfers': () => json(200, []),
      'GET /api/v1/churches': () => json(200, [CHURCH]),
      'GET /api/v1/members': () => json(200, found({ id: 40, name: 'Anna Mollel' })),
      'POST /api/v1/transfers/out': () => json(201, transfer()),
      'GET /api/v1/transfers/5': () => json(200, transfer()),
    })
    renderApp('/transfers')

    await user.click(await screen.findByRole('button', { name: 'Uhamisho wa kwenda' }))
    const dialog = screen.getByRole('dialog', { name: 'Uhamisho wa kwenda' })
    await user.click(within(dialog).getByRole('button', { name: 'Rekodi' }))
    expect(within(dialog).getAllByText('Inahitajika')).toHaveLength(2)
    expect(api.callsTo('POST /api/v1/transfers/out')).toHaveLength(0)

    await user.type(within(dialog).getByLabelText('Muumini'), 'Anna')
    await user.click(await within(dialog).findByRole('button', { name: /Anna Mollel/ }))
    const search = new URL(api.callsTo('GET /api/v1/members').at(-1)!.url).searchParams
    expect(search.getAll('status')).toEqual(['ACTIVE'])
    await user.selectOptions(
      within(dialog).getByLabelText('Kanisa analohamia'),
      'Ngarenaro, Arusha, NETC',
    )
    await user.type(within(dialog).getByLabelText('Sababu ya kuhama'), 'Kazi')
    await user.click(within(dialog).getByRole('button', { name: 'Rekodi' }))

    expect(await screen.findByRole('heading', { name: 'Anna Mollel anahama' })).toBeVisible()
    const body = await api.callsTo('POST /api/v1/transfers/out')[0].json()
    expect(body).toMatchObject({ member_id: 40, other_church_id: 4, reason: 'Kazi', notes: null })
  })

  it('receives a new person from a church added on the spot', async () => {
    const user = userEvent.setup()
    const added = {
      ...CHURCH,
      id: 9,
      name: 'Kijitonyama',
      district_name: null,
      conference_name: null,
    }
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/transfers': () => json(200, []),
      'GET /api/v1/churches': () => json(200, []),
      'POST /api/v1/churches': () => json(201, added),
      'POST /api/v1/transfers/in': () =>
        json(201, transfer({ id: 6, direction: 'IN', member_status: 'NON_MEMBER' })),
      'GET /api/v1/transfers/6': () =>
        json(200, transfer({ id: 6, direction: 'IN', member_status: 'NON_MEMBER' })),
    })
    renderApp('/transfers')

    await user.click(await screen.findByRole('button', { name: 'Uhamisho wa kuja' }))
    const dialog = screen.getByRole('dialog', { name: 'Uhamisho wa kuja' })
    await user.type(within(dialog).getByLabelText('Jina la kwanza'), 'Rehema')
    await user.type(within(dialog).getByLabelText('Jina la ukoo'), 'Massawe')
    await user.selectOptions(within(dialog).getByLabelText('Jinsia'), 'Ke')
    await user.click(within(dialog).getByRole('button', { name: 'Kanisa halipo kwenye orodha?' }))
    await user.type(within(dialog).getByLabelText('Jina la kanisa'), 'Kijitonyama')
    await user.click(within(dialog).getByRole('button', { name: 'Ongeza kanisa' }))
    await user.click(await within(dialog).findByRole('button', { name: 'Rekodi' }))

    expect(await screen.findByRole('heading', { name: 'Anna Mollel anahamia kwetu' })).toBeVisible()
    expect(await api.callsTo('POST /api/v1/churches')[0].json()).toMatchObject({
      name: 'Kijitonyama',
    })
    const body = await api.callsTo('POST /api/v1/transfers/in')[0].json()
    expect(body).toMatchObject({
      other_church_id: 9,
      new_member: { first_name: 'Rehema', last_name: 'Massawe', gender: 'F' },
    })
    expect(body.member_id).toBeUndefined()
  })

  it('asks for the board minute on approval and shows the server refusal', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/transfers/5': () =>
        json(200, transfer({ allowed: ['approve', 'reject', 'cancel'] })),
      'POST /api/v1/transfers/5/approve': [
        () => problem(422, 'BOARD_VOTE_DATE_TOO_EARLY'),
        () =>
          json(
            200,
            transfer({
              status: 'BOARD_APPROVED',
              letter_no: 'BU-2026-0001',
              allowed: ['send_letter', 'cancel', 'letter'],
            }),
          ),
      ],
    })
    renderApp('/transfers/5')

    await user.click(await screen.findByRole('button', { name: 'Bodi imeridhia' }))
    const dialog = screen.getByRole('dialog', { name: 'Bodi imeridhia' })
    await user.click(within(dialog).getByRole('button', { name: 'Bodi imeridhia' }))
    expect(within(dialog).getByText('Inahitajika')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Kumbukumbu ya bodi'), 'Bodi 7/2026')
    await user.click(within(dialog).getByRole('button', { name: 'Bodi imeridhia' }))
    expect(
      await within(dialog).findByText('Tarehe ya uamuzi wa bodi iko kabla ya ombi.'),
    ).toBeVisible()
    await user.click(within(dialog).getByRole('button', { name: 'Bodi imeridhia' }))

    expect(await screen.findByRole('button', { name: 'Pakua barua (PDF)' })).toBeVisible()
    expect(screen.getAllByText('BU-2026-0001')).toHaveLength(2) // header and details
    const body = await api.callsTo('POST /api/v1/transfers/5/approve')[1].json()
    expect(body.board_minute_ref).toBe('Bodi 7/2026')
  })

  it('shows a transfer to the pastor without any step to take', async () => {
    mockApi({
      ...session({ 'members.read': null }),
      'GET /api/v1/transfers/5': () => json(200, transfer({ status: 'LETTER_SENT' })),
    })
    renderApp('/transfers/5')

    expect(await screen.findByRole('heading', { name: 'Anna Mollel anahama' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'Anna Mollel' })).toBeVisible()
    expect(screen.queryByRole('button', { name: /Bodi|Barua|Pakua|Sitisha|Kataa/ })).toBeNull()
  })
})
