import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'
import { suggestUsername } from '../members/username'
import { sameGrants } from './api'

// Made-up people only (PDPA 2022).
const ADMIN = { 'users.manage': null, 'members.read': null, 'settings.manage': null }

function session(permissions: Record<string, number[] | null> = ADMIN, id = 1) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ id, permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

const ROLES: Schemas['RoleOut'][] = [
  { code: 'ADMIN', name: 'Msimamizi wa Mfumo', description: null, permissions: [] },
  { code: 'TREASURER', name: 'Mhazini', description: null, permissions: [] },
  { code: 'ELDER', name: 'Mzee wa Kanisa', description: null, permissions: [] },
  { code: 'DEPT_LEADER', name: 'Kiongozi wa Idara', description: null, permissions: [] },
]
const DEPARTMENTS = [
  { id: 6, code: 'KWAYA', name_sw: 'Kwaya', name_en: 'Choir', is_active: true },
  { id: 8, code: 'VIJANA', name_sw: 'Vijana', name_en: 'Youth', is_active: true },
]

function account(overrides: Partial<Schemas['UserDetailOut']> = {}): Schemas['UserDetailOut'] {
  return {
    id: 30,
    username: 'juma.mfano',
    full_name: 'Juma Mfano',
    email: null,
    phone: null,
    member_id: null,
    member_name: null,
    preferred_language: 'sw',
    is_active: true,
    must_change_password: false,
    mfa_enabled: true,
    locked_until: null,
    last_login_at: '2026-12-18T07:30:00Z',
    created_at: '2026-12-01T08:00:00Z',
    roles: [{ role_code: 'DEPT_LEADER', department_id: 6 }],
    ...overrides,
  }
}

const reference = {
  'GET /api/v1/roles': () => json(200, ROLES),
  'GET /api/v1/departments': () => json(200, DEPARTMENTS),
}
const page = (items: Schemas['UserDetailOut'][]) => ({
  items,
  total: items.length,
  page: 1,
  page_size: 50,
})

describe('helpers', () => {
  it('compares grants whatever their order', () => {
    expect(
      sameGrants(
        [
          { role_code: 'ELDER', department_id: 6 },
          { role_code: 'ELDER', department_id: null },
        ],
        [
          { role_code: 'ELDER', department_id: null },
          { role_code: 'ELDER', department_id: 6 },
        ],
      ),
    ).toBe(true)
    expect(sameGrants([{ role_code: 'ELDER', department_id: 6 }], [])).toBe(false)
    expect(suggestUsername('Neema Grace Mwakalinga')).toBe('neema.mwakalinga')
  })
})

describe('Watumiaji', () => {
  it('lists users with their roles and state, and filters them', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(),
      ...reference,
      'GET /api/v1/users': () =>
        json(
          200,
          page([
            account(),
            account({
              id: 31,
              username: 'asha',
              full_name: 'Asha Mfano',
              is_active: false,
              roles: [],
              member_name: 'Asha Mfano',
            }),
          ]),
        ),
    })
    renderApp('/')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    await user.click(within(nav).getByRole('link', { name: 'Watumiaji' }))

    const row = (await screen.findByRole('link', { name: 'Juma Mfano' })).closest('tr')!
    expect(await within(row).findByText('Kiongozi wa Idara: Kwaya')).toBeInTheDocument()
    expect(within(row).getByText('Hatua mbili ipo')).toBeInTheDocument()
    const other = screen.getByRole('link', { name: 'Asha Mfano' }).closest('tr')!
    expect(within(other).getByText('Imezimwa')).toBeInTheDocument()
    expect(api.callsTo('GET /api/v1/users')[0].url).toContain('active=true')

    await user.selectOptions(screen.getByLabelText('Jukumu'), 'TREASURER')
    await user.selectOptions(screen.getByLabelText('Hali'), 'all')
    await waitFor(() => {
      const last = new URL(api.callsTo('GET /api/v1/users').at(-1)!.url).searchParams
      expect(last.get('role')).toBe('TREASURER')
      expect(last.get('active')).toBeNull()
    })
  })

  it('creates a user with roles and shows the temporary password once', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(),
      ...reference,
      'GET /api/v1/users': () => json(200, page([])),
      'POST /api/v1/users': () =>
        json(201, { user: account({ id: 32 }), temporary_password: 'Muda-5678-Siri' }),
      'GET /api/v1/users/32': () => json(200, account({ id: 32 })),
    })
    const { router } = renderApp('/settings/users')
    await user.click(await screen.findByRole('button', { name: 'Mtumiaji mpya' }))
    const dialog = screen.getByRole('dialog', { name: 'Mtumiaji mpya' })
    await user.type(within(dialog).getByLabelText('Jina kamili'), 'Juma Mfano')
    await user.type(within(dialog).getByLabelText('Jina la mtumiaji'), 'juma.mfano')
    await user.click(await within(dialog).findByRole('checkbox', { name: 'Mhazini' }))
    await user.selectOptions(
      within(dialog).getByLabelText('Ongeza idara ya Kiongozi wa Idara'),
      '6',
    )
    expect(
      within(dialog).getByRole('list', { name: 'Idara: Kiongozi wa Idara' }),
    ).toHaveTextContent('Kwaya')
    await user.click(within(dialog).getByRole('button', { name: 'Unda mtumiaji' }))

    expect(await screen.findByTestId('temporary-password')).toHaveTextContent('Muda-5678-Siri')
    const body = (await api.callsTo('POST /api/v1/users')[0].json()) as Record<string, unknown>
    expect(body).toMatchObject({
      username: 'juma.mfano',
      full_name: 'Juma Mfano',
      email: null,
      member_id: null,
      roles: [
        { role_code: 'TREASURER', department_id: null },
        { role_code: 'DEPT_LEADER', department_id: 6 },
      ],
    })
    await user.click(screen.getByRole('button', { name: 'Funga' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/settings/users/32'))
  })

  it('changes roles, shows the server’s refusal, and resets a password', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(),
      ...reference,
      'GET /api/v1/users/30': () => json(200, account()),
      'PUT /api/v1/users/30/roles': [
        () => problem(422, 'DEPARTMENT_REQUIRED'),
        () => json(200, account({ roles: [{ role_code: 'ELDER', department_id: null }] })),
      ],
      'POST /api/v1/users/30/reset-password': () =>
        json(200, {
          user: account({ must_change_password: true }),
          temporary_password: 'Mpya-1111',
        }),
    })
    renderApp('/settings/users/30')
    expect(await screen.findByRole('heading', { name: 'Juma Mfano' })).toBeInTheDocument()
    const save = screen.getByRole('button', { name: 'Hifadhi majukumu' })
    expect(save).toBeDisabled()

    await user.click(await screen.findByRole('button', { name: 'Ondoa Kwaya' }))
    await user.click(screen.getByRole('checkbox', { name: 'Kanisa zima' }))
    await user.click(save)
    expect(
      await screen.findByText('Kiongozi wa idara anahitaji idara anayoiongoza.'),
    ).toBeInTheDocument()
    await user.click(save)
    await waitFor(() => expect(api.callsTo('PUT /api/v1/users/30/roles')).toHaveLength(2))
    const sent = (await api.callsTo('PUT /api/v1/users/30/roles')[1].json()) as {
      roles: unknown[]
    }
    expect(sent.roles).toEqual([{ role_code: 'ELDER', department_id: null }])

    await user.click(screen.getByRole('button', { name: 'Weka nenosiri upya' }))
    const confirm = screen.getByRole('dialog', { name: 'Weka nenosiri upya' })
    await user.click(within(confirm).getByRole('button', { name: 'Weka nenosiri upya' }))
    expect(await screen.findByTestId('temporary-password')).toHaveTextContent('Mpya-1111')
  })

  it('offers no reset or deactivation on the administrator’s own account', async () => {
    mockApi({
      ...session(ADMIN, 30),
      ...reference,
      'GET /api/v1/users/30': () =>
        json(200, account({ roles: [{ role_code: 'ADMIN', department_id: null }] })),
    })
    renderApp('/settings/users/30')
    expect(await screen.findByText(/Hii ni akaunti yako mwenyewe/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Weka nenosiri upya' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Zima akaunti' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Mtoe kwenye kila kifaa' })).toBeInTheDocument()
  })

  it('is closed to everyone but the administrator', async () => {
    mockApi(session({ 'members.read': null, 'settings.manage': null }))
    renderApp('/settings/users')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).queryByRole('link', { name: 'Watumiaji' })).not.toBeInTheDocument()
  })
})
