import { cleanup, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { json, makeMe, mockApi, renderApp, tokens } from '../../test/api'

function session(overrides: Parameters<typeof makeMe>[0] = {}) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () =>
      json(
        200,
        makeMe({ permissions: { 'members.read': null, 'audit.read': null }, ...overrides }),
      ),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

const menu = () => screen.findByRole('navigation', { name: 'Menyu kuu' })

describe('the main menu', () => {
  it('groups related pages, and shows only the groups the user may use', async () => {
    const user = userEvent.setup()
    mockApi(session())
    renderApp('/')
    const nav = await menu()

    const membership = within(nav).getByRole('button', { name: 'Ushirika' })
    expect(membership).toHaveAttribute('aria-expanded', 'false')
    expect(within(nav).queryByRole('link', { name: 'Waumini' })).not.toBeInTheDocument()

    await user.click(membership)
    expect(membership).toHaveAttribute('aria-expanded', 'true')
    expect(within(nav).getByRole('link', { name: 'Waumini' })).toBeInTheDocument()
    await user.click(membership)
    expect(within(nav).queryByRole('link', { name: 'Waumini' })).not.toBeInTheDocument()

    expect(within(nav).getByRole('button', { name: 'Utawala' })).toBeInTheDocument()
    expect(
      within(nav).queryByRole('button', { name: 'Matumizi na bajeti' }),
    ).not.toBeInTheDocument()
    expect(
      within(nav).queryByRole('button', { name: 'Mipangilio ya fedha' }),
    ).not.toBeInTheDocument()
  })

  it('opens the group of the current page, and remembers the groups left open', async () => {
    const user = userEvent.setup()
    mockApi({
      ...session(),
      'GET /api/v1/audit-logs/facets': () =>
        json(200, { actions: [], entity_types: [], users: [] }),
      'GET /api/v1/audit-logs': () => json(200, { items: [], total: 0, page: 1, page_size: 25 }),
    })
    renderApp('/settings/audit-log')
    let nav = await menu()
    expect(within(nav).getByRole('button', { name: 'Utawala' })).toHaveAttribute(
      'aria-expanded',
      'true',
    )
    expect(within(nav).getByRole('link', { name: 'Kumbukumbu za ukaguzi' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    await user.click(within(nav).getByRole('button', { name: 'Ushirika' }))
    cleanup()

    renderApp('/')
    nav = await menu()
    expect(within(nav).getByRole('link', { name: 'Waumini' })).toBeInTheDocument()
  })

  it('narrows to icons, opens a group beside them, and remembers it', async () => {
    const user = userEvent.setup()
    mockApi(session())
    renderApp('/')
    let nav = await menu()

    await user.click(screen.getByRole('button', { name: 'Kunja menyu' }))
    expect(within(nav).getByRole('link', { name: 'Dashibodi' })).toBeInTheDocument()
    const membership = within(nav).getByRole('button', { name: 'Ushirika' })
    await user.click(membership)
    expect(membership).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('link', { name: 'Waumini' })).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('link', { name: 'Waumini' })).not.toBeInTheDocument()
    expect(membership).toHaveFocus()
    cleanup()

    renderApp('/')
    nav = await menu()
    await user.click(screen.getByRole('button', { name: 'Panua menyu' }))
    expect(screen.getByRole('button', { name: 'Kunja menyu' })).toBeInTheDocument()
  })
})

describe('the account menu', () => {
  it('holds the account actions', async () => {
    const user = userEvent.setup()
    mockApi(session({ mfa_enabled: false }))
    renderApp('/')
    const account = await screen.findByRole('button', { name: 'Akaunti yangu: Mweka Hazina' })
    expect(screen.queryByRole('link', { name: 'Badilisha nenosiri' })).not.toBeInTheDocument()

    await user.click(account)
    expect(screen.getByRole('link', { name: 'Badilisha nenosiri' })).toHaveAttribute(
      'href',
      '/password',
    )
    expect(
      screen.getByRole('link', { name: 'Washa uthibitisho wa hatua mbili' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Toka' })).toBeInTheDocument()

    await user.keyboard('{Escape}')
    expect(screen.queryByRole('button', { name: 'Toka' })).not.toBeInTheDocument()
    expect(account).toHaveFocus()
  })
})
