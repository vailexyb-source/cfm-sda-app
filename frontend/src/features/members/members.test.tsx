import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'

// Made-up people only (PDPA 2022: no real names in tests).
const CLERK = {
  'members.read': null,
  'members.write': null,
  'members.status': null,
}

function session(permissions: Record<string, number[] | null> = CLERK) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

function listItem(overrides: Partial<Schemas['MemberListItem']> = {}): Schemas['MemberListItem'] {
  return {
    id: 7,
    member_no: 'MKG-00007',
    first_name: 'Asha',
    middle_name: null,
    last_name: 'Mfano',
    full_name: 'Asha Mfano',
    gender: 'F',
    age: 34,
    phone: '+255712000111',
    membership_status: 'ACTIVE',
    household: { id: 3, name: 'Familia ya Mfano' },
    ...overrides,
  }
}

function member(overrides: Partial<Schemas['MemberOut']> = {}): Schemas['MemberOut'] {
  return {
    ...listItem(),
    date_of_birth: '1992-03-14',
    marital_status: 'MARRIED',
    alt_phone: null,
    email: null,
    residence: 'Mikongeni',
    occupation: null,
    household_role: 'SPOUSE',
    join_method: 'BAPTISM',
    join_date: '2010-06-05',
    baptism_date: '2010-06-05',
    baptism_place: null,
    baptized_by: null,
    previous_church: null,
    notes: null,
    created_at: '2026-12-01T08:00:00Z',
    updated_at: '2026-12-02T08:00:00Z',
    status_history: [
      {
        from_status: null,
        to_status: 'ACTIVE',
        effective_date: '2026-12-01',
        reason: 'Usajili',
        board_minute_ref: null,
        changed_by_name: 'Karani',
        changed_at: '2026-12-01T08:00:00Z',
      },
    ],
    ...overrides,
  }
}

const page = (items: Schemas['MemberListItem'][]) => ({
  items,
  total: items.length,
  page: 1,
  page_size: 50,
})
const noHouseholds = () => json(200, { items: [], total: 0, page: 1, page_size: 200 })

describe('navigation', () => {
  it('shows member screens only to users who may read all members', async () => {
    mockApi(session({ 'members.read': null }))
    renderApp('/')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).getByRole('link', { name: 'Waumini' })).toBeInTheDocument()
    expect(within(nav).queryByRole('link', { name: 'Idara' })).not.toBeInTheDocument()
  })

  it('refuses the member list to a department-limited grant (gap G20)', async () => {
    const api = mockApi(session({ 'members.read': [4] }))
    renderApp('/members')
    expect(await screen.findByText('Huna ruhusa ya kufanya hivi.')).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).queryByRole('link', { name: 'Waumini' })).not.toBeInTheDocument()
    expect(api.callsTo('GET /api/v1/members')).toHaveLength(0)
  })
})

describe('member list', () => {
  it('lists members and searches by the text entered', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(),
      'GET /api/v1/members': () => json(200, page([listItem()])),
    })
    const { router } = renderApp('/members')
    expect(await screen.findByRole('link', { name: 'Asha Mfano' })).toBeInTheDocument()
    expect(screen.getByText('MKG-00007')).toBeInTheDocument()

    await user.type(screen.getByRole('searchbox', { name: 'Tafuta' }), 'asha')
    await user.click(screen.getByRole('button', { name: 'Tafuta' }))
    await waitFor(() => expect(router.state.location.search).toBe('?q=asha'))
    await waitFor(() => {
      const last = api.callsTo('GET /api/v1/members').at(-1)!
      expect(new URL(last.url).searchParams.get('q')).toBe('asha')
    })
  })

  it('filters by status', async () => {
    const user = userEvent.setup()
    const api = mockApi({ ...session(), 'GET /api/v1/members': () => json(200, page([])) })
    renderApp('/members')
    expect(await screen.findByText('Hakuna muumini anayelingana.')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Hali'), 'DECEASED')
    await waitFor(() => {
      const last = api.callsTo('GET /api/v1/members').at(-1)!
      expect(new URL(last.url).searchParams.getAll('status')).toEqual(['DECEASED'])
    })
  })
})

describe('registering a member', () => {
  it('checks required fields before calling the server', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(),
      'GET /api/v1/households': noHouseholds,
      'GET /api/v1/churches': () => json(200, []),
    })
    renderApp('/members/new')
    await user.click(await screen.findByRole('button', { name: 'Hifadhi' }))
    expect(await screen.findAllByText('Inahitajika')).toHaveLength(3)
    expect(screen.getByLabelText('Jina la kwanza')).toHaveAttribute('aria-invalid', 'true')
    expect(api.callsTo('POST /api/v1/members')).toHaveLength(0)
  })

  it('warns about a possible duplicate, then saves when asked again', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(),
      'GET /api/v1/households': noHouseholds,
      'GET /api/v1/churches': () => json(200, []),
      'GET /api/v1/members/duplicates': () =>
        json(200, [{ reason: 'PHONE', member: listItem({ id: 9, full_name: 'Asha Mwingine' }) }]),
      'POST /api/v1/members': () => json(201, member({ id: 12 })),
      'GET /api/v1/members/12': () => json(200, member({ id: 12 })),
      'GET /api/v1/members/12/history': () => json(200, []),
    })
    const { router } = renderApp('/members/new')
    await user.type(await screen.findByLabelText('Jina la kwanza'), ' Asha ')
    await user.type(screen.getByLabelText('Jina la ukoo'), 'Mfano')
    await user.selectOptions(screen.getByLabelText('Jinsia'), 'F')
    await user.type(screen.getByLabelText('Simu'), '0712 000 111')
    await user.click(screen.getByRole('button', { name: 'Hifadhi' }))

    expect(await screen.findByText('Huyu anaweza kuwa amesajiliwa tayari:')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Asha Mwingine' })).toBeInTheDocument()
    expect(api.callsTo('POST /api/v1/members')).toHaveLength(0)
    const check = new URL(api.callsTo('GET /api/v1/members/duplicates')[0].url).searchParams
    expect(check.get('first_name')).toBe('Asha')
    expect(check.get('phone')).toBe('0712 000 111')

    await user.click(screen.getByRole('button', { name: 'Hifadhi hata hivyo' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/members/12'))
    const body = await api.callsTo('POST /api/v1/members')[0].json()
    expect(body).toMatchObject({
      first_name: 'Asha',
      last_name: 'Mfano',
      gender: 'F',
      phone: '0712 000 111',
      membership_status: 'ACTIVE',
      middle_name: null,
      household_id: null,
    })
  })

  it('shows the server rule that failed', async () => {
    const user = userEvent.setup()
    mockApi({
      ...session(),
      'GET /api/v1/households': noHouseholds,
      'GET /api/v1/churches': () => json(200, []),
      'GET /api/v1/members/duplicates': () => json(200, []),
      'POST /api/v1/members': () => problem(422, 'JOIN_DATE_BEFORE_BIRTH'),
    })
    renderApp('/members/new')
    await user.type(await screen.findByLabelText('Jina la kwanza'), 'Asha')
    await user.type(screen.getByLabelText('Jina la ukoo'), 'Mfano')
    await user.selectOptions(screen.getByLabelText('Jinsia'), 'F')
    await user.click(screen.getByRole('button', { name: 'Hifadhi' }))
    expect(
      await screen.findByText('Tarehe ya kujiunga iko kabla ya tarehe ya kuzaliwa.'),
    ).toBeInTheDocument()
  })
})

describe('editing a member', () => {
  it('shows the saved household and previous church once their lists arrive', async () => {
    mockApi({
      ...session(),
      'GET /api/v1/members/7': () =>
        json(200, member({ previous_church: { id: 4, name: 'Kanisa la Zamani' } })),
      'GET /api/v1/households': () =>
        json(200, {
          items: [
            {
              id: 2,
              name: 'Familia Nyingine',
              address: null,
              phone: null,
              is_active: true,
              member_count: 1,
            },
            {
              id: 3,
              name: 'Familia ya Mfano',
              address: null,
              phone: null,
              is_active: true,
              member_count: 2,
            },
          ],
          total: 2,
          page: 1,
          page_size: 200,
        }),
      'GET /api/v1/churches': () =>
        json(200, [
          {
            id: 4,
            name: 'Kanisa la Zamani',
            district_name: null,
            conference_name: null,
            address: null,
            phone: null,
            email: null,
          },
        ]),
    })
    renderApp('/members/7/edit')
    expect(await screen.findByLabelText('Familia')).toHaveValue('3')
    expect(screen.getByLabelText('Kanisa la awali')).toHaveValue('4')
    expect(screen.getByLabelText('Hali ya ndoa')).toHaveValue('MARRIED')
  })
})

describe('member profile', () => {
  it('shows details, status history and change history', async () => {
    mockApi({
      ...session(),
      'GET /api/v1/members/7': () => json(200, member()),
      'GET /api/v1/members/7/history': () =>
        json(200, [
          {
            occurred_at: '2026-12-02T08:00:00Z',
            action: 'UPDATE',
            user_name: 'Karani',
            changes: [
              { field: 'marital_status', before: 'SINGLE', after: 'MARRIED' },
              {
                field: 'household_id',
                before: null,
                after: 3,
                before_label: null,
                after_label: 'Familia ya Mfano',
              },
            ],
          },
        ]),
    })
    renderApp('/members/7')
    expect(await screen.findByRole('heading', { name: 'Asha Mfano' })).toBeInTheDocument()
    expect(screen.getByText(/14\/03\/1992/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Familia ya Mfano' })).toHaveAttribute(
      'href',
      '/households/3',
    )
    expect(await screen.findByText('Hajaoa/Hajaolewa → Ameoa/Ameolewa')).toBeInTheDocument()
    expect(screen.getByText('— → Familia ya Mfano')).toBeInTheDocument()
  })

  it('records a status change with its date and reason', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(),
      'GET /api/v1/members/7': () => json(200, member()),
      'GET /api/v1/members/7/history': () => json(200, []),
      'POST /api/v1/members/7/status': () =>
        json(200, member({ membership_status: 'TRANSFERRED_OUT' })),
    })
    renderApp('/members/7')
    await user.click(await screen.findByRole('button', { name: 'Badilisha hali' }))
    const dialog = screen.getByRole('dialog', { name: 'Badilisha hali' })
    const status = within(dialog).getByLabelText('Hali mpya')
    expect(within(status).queryByRole('option', { name: 'Hai' })).not.toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    expect(await within(dialog).findAllByText('Inahitajika')).toHaveLength(2)

    await user.selectOptions(status, 'TRANSFERRED_OUT')
    await user.type(within(dialog).getByLabelText('Sababu'), 'Amehamia Arusha')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const body = await api.callsTo('POST /api/v1/members/7/status')[0].json()
    expect(body).toMatchObject({
      status: 'TRANSFERRED_OUT',
      reason: 'Amehamia Arusha',
      board_minute_ref: null,
    })
    expect(body.effective_date).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })

  it('hides edit and status actions from read-only users', async () => {
    mockApi({
      ...session({ 'members.read': null }),
      'GET /api/v1/members/7': () => json(200, member()),
      'GET /api/v1/members/7/history': () => json(200, []),
    })
    renderApp('/members/7')
    expect(await screen.findByRole('heading', { name: 'Asha Mfano' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Badilisha hali' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Hariri' })).not.toBeInTheDocument()
  })
})

describe('language', () => {
  it('saves the chosen language to the profile', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(),
      'PATCH /api/v1/me': () => json(200, makeMe({ preferred_language: 'en' })),
    })
    renderApp('/')
    await user.click(await screen.findByRole('button', { name: 'en' }))
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    await waitFor(() => expect(api.callsTo('PATCH /api/v1/me')).toHaveLength(1))
    expect(await api.callsTo('PATCH /api/v1/me')[0].json()).toEqual({ preferred_language: 'en' })
  })
})

describe('a member’s sign-in account', () => {
  const ADMIN = { 'members.read': null, 'users.manage': null }
  const noAccounts = () => json(200, { items: [], total: 0, page: 1, page_size: 50 })

  function account(roles: string[]): Schemas['UserDetailOut'] {
    return {
      id: 30,
      username: 'asha.mfano',
      full_name: 'Asha Mfano',
      email: null,
      phone: null,
      member_id: 7,
      preferred_language: 'sw',
      is_active: true,
      must_change_password: true,
      mfa_enabled: false,
      locked_until: null,
      last_login_at: null,
      created_at: '2026-12-19T08:00:00Z',
      roles: roles.map((role_code) => ({ role_code, department_id: null })),
    }
  }

  it('lets the administrator open one that sees only the member’s own giving', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(ADMIN),
      'GET /api/v1/members/7': () => json(200, member()),
      'GET /api/v1/members/7/history': () => json(200, []),
      'GET /api/v1/users': noAccounts,
      'POST /api/v1/users': () =>
        json(201, { user: account(['MEMBER']), temporary_password: 'Muda-1234-Siri' }),
    })
    renderApp('/members/7')
    await user.click(await screen.findByRole('button', { name: 'Fungua akaunti ya mshiriki' }))
    const dialog = screen.getByRole('dialog', { name: 'Fungua akaunti ya mshiriki' })
    expect(within(dialog).getByLabelText('Jina la mtumiaji')).toHaveValue('asha.mfano')
    await user.click(within(dialog).getByRole('button', { name: 'Fungua akaunti' }))

    expect(await screen.findByTestId('temporary-password')).toHaveTextContent('Muda-1234-Siri')
    const body = (await api.callsTo('POST /api/v1/users')[0].json()) as Record<string, unknown>
    expect(body).toMatchObject({
      username: 'asha.mfano',
      member_id: 7,
      roles: [{ role_code: 'MEMBER', department_id: null }],
    })
    expect(new URL(api.callsTo('GET /api/v1/users')[0].url).searchParams.get('member_id')).toBe('7')
  })

  it('adds MEMBER to an account already linked, keeping its roles', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(ADMIN),
      'GET /api/v1/members/7': () => json(200, member()),
      'GET /api/v1/members/7/history': () => json(200, []),
      'GET /api/v1/users': () =>
        json(200, { items: [account(['CLERK'])], total: 1, page: 1, page_size: 50 }),
      'GET /api/v1/users/30': () => json(200, account(['CLERK'])),
      'PUT /api/v1/users/30/roles': () => json(200, account(['CLERK', 'MEMBER'])),
    })
    renderApp('/members/7')
    await user.click(await screen.findByRole('button', { name: 'Mruhusu aone michango yake' }))
    expect(await screen.findByText('Anaona michango yake')).toBeInTheDocument()
    const body = (await api.callsTo('PUT /api/v1/users/30/roles')[0].json()) as {
      roles: { role_code: string }[]
    }
    expect(body.roles.map((r) => r.role_code)).toEqual(['CLERK', 'MEMBER'])
  })

  it('is not shown to those who do not manage users', async () => {
    const api = mockApi({
      ...session(),
      'GET /api/v1/members/7': () => json(200, member()),
      'GET /api/v1/members/7/history': () => json(200, []),
    })
    renderApp('/members/7')
    expect(await screen.findByRole('heading', { name: 'Asha Mfano' })).toBeInTheDocument()
    expect(screen.queryByText('Akaunti ya kuingia')).not.toBeInTheDocument()
    expect(api.callsTo('GET /api/v1/users')).toHaveLength(0)
  })
})
