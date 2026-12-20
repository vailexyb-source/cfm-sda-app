import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'

function session(permissions: Record<string, number[] | null>) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

const ADMIN = { 'settings.manage': null }

const profile = {
  name: 'Kanisa la Mfano',
  district_name: null,
  conference_name: null,
  union_name: null,
  pastor_name: null,
  address: null,
  phone: null,
  email: null,
  currency_code: 'TZS',
  fiscal_year_start_month: 1,
  member_no_prefix: 'MKG',
  expiry_alert_days: 30,
  updated_at: '2026-12-01T08:00:00Z',
}

describe('church profile', () => {
  it('saves the whole profile, upper-casing the prefix', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(ADMIN),
      'GET /api/v1/church-profile': () => json(200, profile),
      'PUT /api/v1/church-profile': () => json(200, { ...profile, member_no_prefix: 'MKN' }),
    })
    renderApp('/settings/church')
    const prefix = await screen.findByLabelText('Kianzio cha namba ya muumini')
    await user.clear(prefix)
    await user.type(prefix, 'mkn')
    await user.type(screen.getByLabelText('Mchungaji wa kanisa'), '  Mch. Daudi Mollel ')
    await user.click(screen.getByRole('button', { name: 'Hifadhi' }))
    expect(await screen.findByText('Imehifadhiwa.')).toBeInTheDocument()
    expect(await api.callsTo('PUT /api/v1/church-profile')[0].json()).toEqual({
      name: 'Kanisa la Mfano',
      district_name: null,
      conference_name: null,
      union_name: null,
      pastor_name: 'Mch. Daudi Mollel',
      address: null,
      phone: null,
      email: null,
      fiscal_year_start_month: 1,
      member_no_prefix: 'MKN',
      expiry_alert_days: 30,
    })
  })

  it('is not offered to users without settings.manage', async () => {
    mockApi(session({ 'members.read': null }))
    renderApp('/settings/church')
    expect(await screen.findByText('Huna ruhusa ya kufanya hivi.')).toBeInTheDocument()
  })
})

describe('departments', () => {
  const department = {
    id: 1,
    code: 'YOUTH',
    name_sw: 'Vijana',
    name_en: 'Youth',
    description: null,
    display_order: 1,
    is_active: true,
  }

  it('lists all departments and reports a code already in use', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(ADMIN),
      'GET /api/v1/departments': () => json(200, [department]),
      'POST /api/v1/departments': () => problem(409, 'DEPARTMENT_CODE_TAKEN'),
    })
    renderApp('/settings/departments')
    expect(await screen.findByText('Vijana')).toBeInTheDocument()
    const list = new URL(api.callsTo('GET /api/v1/departments')[0].url)
    expect(list.searchParams.get('include_inactive')).toBe('true')

    await user.click(screen.getByRole('button', { name: 'Idara mpya' }))
    const dialog = screen.getByRole('dialog', { name: 'Idara mpya' })
    await user.type(within(dialog).getByLabelText('Msimbo'), 'youth')
    await user.type(within(dialog).getByLabelText('Jina kwa Kiswahili'), 'Vijana')
    await user.type(within(dialog).getByLabelText('Jina kwa Kiingereza'), 'Youth')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    expect(
      await within(dialog).findByText('Idara nyingine tayari ina msimbo huu.'),
    ).toBeInTheDocument()
    expect(await api.callsTo('POST /api/v1/departments')[0].json()).toMatchObject({
      code: 'YOUTH',
      display_order: 0,
    })
  })

  it('edits a department without changing its code', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(ADMIN),
      'GET /api/v1/departments': () => json(200, [department]),
      'PATCH /api/v1/departments/1': () => json(200, { ...department, is_active: false }),
    })
    renderApp('/settings/departments')
    await user.click(await screen.findByRole('button', { name: 'Hariri YOUTH' }))
    const dialog = screen.getByRole('dialog', { name: 'Hariri idara' })
    expect(within(dialog).getByLabelText('Msimbo')).toHaveAttribute('readonly')
    await user.click(within(dialog).getByLabelText('Inatumika'))
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const body = await api.callsTo('PATCH /api/v1/departments/1')[0].json()
    expect(body).toEqual({
      name_sw: 'Vijana',
      name_en: 'Youth',
      description: null,
      display_order: 1,
      is_active: false,
    })
  })
})

describe('households', () => {
  it('creates a household and opens it', async () => {
    const user = userEvent.setup()
    const created = { id: 5, name: 'Familia ya Mfano', address: null, phone: null, is_active: true }
    const api = mockApi({
      ...session({ 'members.read': null, 'members.write': null }),
      'GET /api/v1/households': () => json(200, { items: [], total: 0, page: 1, page_size: 50 }),
      'POST /api/v1/households': () => json(201, { ...created, member_count: 0 }),
      'GET /api/v1/households/5': () => json(200, { ...created, member_count: 0, members: [] }),
    })
    const { router } = renderApp('/households')
    await user.click(await screen.findByRole('button', { name: 'Familia mpya' }))
    const dialog = screen.getByRole('dialog', { name: 'Familia mpya' })
    await user.type(within(dialog).getByLabelText('Jina'), 'Familia ya Mfano')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/households/5'))
    expect(await screen.findByText('Bado hakuna waumini katika familia hii.')).toBeInTheDocument()
    expect(await api.callsTo('POST /api/v1/households')[0].json()).toEqual({
      name: 'Familia ya Mfano',
      address: null,
      phone: null,
    })
  })
})
