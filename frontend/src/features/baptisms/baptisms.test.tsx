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

const CLERK = { 'baptisms.manage': null, 'members.read': null, 'members.write': null }
const PASTOR = { 'members.read': null }

function record(overrides: Partial<Schemas['BaptismRecordOut']> = {}): Schemas['BaptismRecordOut'] {
  return {
    id: 11,
    baptism_event_id: 3,
    event_date: '2026-12-05',
    location: 'Mto Themi',
    officiating_pastor: 'Mch. Laizer',
    member_id: 40,
    member_no: 'MKG-00040',
    member_name: 'Daudi Kimaro',
    gender: 'M',
    date_of_birth: null,
    member_status: 'ACTIVE',
    certificate_no: 'UB-2026-0001',
    created_at: '2026-12-06T08:00:00Z',
    ...overrides,
  }
}

function event(overrides: Partial<Schemas['EventOut']> = {}): Schemas['EventOut'] {
  return {
    id: 3,
    event_date: '2026-12-05',
    location: 'Mto Themi',
    officiating_pastor: 'Mch. Laizer',
    notes: null,
    baptized: 0,
    created_by_name: 'Karani',
    records: [],
    allowed: ['edit', 'add_candidate'],
    ...overrides,
  }
}

describe('Baptisms', () => {
  it('lists a period with its total and records a new baptism', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/baptism-events': () =>
        json(200, [
          { ...event({ baptized: 4 }), records: undefined, allowed: undefined },
          { ...event({ id: 2, event_date: '2026-06-06', baptized: 2 }) },
        ]),
      'POST /api/v1/baptism-events': () => json(201, event()),
      'GET /api/v1/baptism-events/3': () => json(200, event()),
    })
    renderApp('/baptisms')

    expect(await screen.findByText('Watu 6 walibatizwa katika kipindi hiki')).toBeVisible()
    const query = new URL(api.callsTo('GET /api/v1/baptism-events')[0].url).searchParams
    expect(query.get('date_from')).toMatch(/^\d{4}-01-01$/)

    await user.click(screen.getByRole('button', { name: 'Rekodi ubatizo' }))
    const dialog = screen.getByRole('dialog', { name: 'Rekodi ubatizo' })
    await user.click(within(dialog).getByRole('button', { name: 'Rekodi' }))
    expect(within(dialog).getAllByText('Inahitajika')).toHaveLength(2)
    await user.clear(within(dialog).getByLabelText('Tarehe ya ubatizo'))
    await user.type(within(dialog).getByLabelText('Tarehe ya ubatizo'), '2026-12-05')
    await user.type(within(dialog).getByLabelText('Mahali'), 'Mto Themi')
    await user.type(within(dialog).getByLabelText('Mchungaji aliyebatiza'), 'Mch. Laizer')
    await user.click(within(dialog).getByRole('button', { name: 'Rekodi' }))

    expect(await screen.findByRole('heading', { name: 'Ubatizo wa 05/12/2026' })).toBeVisible()
    const body = await api.callsTo('POST /api/v1/baptism-events')[0].json()
    expect(body).toEqual({
      event_date: '2026-12-05',
      location: 'Mto Themi',
      officiating_pastor: 'Mch. Laizer',
      notes: null,
    })
  })

  it('adds a new person, who gets a certificate number', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/baptism-events/3': () => json(200, event()),
      'POST /api/v1/baptism-events/3/candidates': () =>
        json(201, event({ baptized: 1, records: [record()] })),
    })
    renderApp('/baptisms/3')

    await user.click(await screen.findByRole('button', { name: 'Ongeza aliyebatizwa' }))
    const dialog = screen.getByRole('dialog', { name: 'Ongeza aliyebatizwa' })
    expect(within(dialog).getByText(/05\/12\/2026, Mto Themi, na Mch. Laizer/)).toBeVisible()
    await user.type(within(dialog).getByLabelText('Jina la kwanza'), 'Daudi')
    await user.type(within(dialog).getByLabelText('Jina la ukoo'), 'Kimaro')
    await user.selectOptions(within(dialog).getByLabelText('Jinsia'), 'M')
    await user.click(within(dialog).getByRole('button', { name: 'Ongeza' }))

    expect(await screen.findByText('UB-2026-0001')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Cheti cha Daudi Kimaro' })).toBeVisible()
    const body = await api.callsTo('POST /api/v1/baptism-events/3/candidates')[0].json()
    expect(body.new_member).toMatchObject({
      first_name: 'Daudi',
      last_name: 'Kimaro',
      gender: 'M',
      membership_status: 'ACTIVE',
    })
  })

  it('links a known record and shows the server refusal', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/baptism-events/3': () => json(200, event()),
      'GET /api/v1/members': () =>
        json(200, {
          items: [
            {
              id: 41,
              member_no: 'MKG-00041',
              full_name: 'Neema Mushi',
              first_name: 'Neema',
              middle_name: null,
              last_name: 'Mushi',
              gender: 'F',
              phone: null,
              membership_status: 'NON_MEMBER',
              household: null,
              age: 14,
            },
          ],
          total: 1,
          page: 1,
          page_size: 8,
        }),
      'POST /api/v1/baptism-events/3/candidates': () => problem(409, 'BAPTISM_ALREADY_RECORDED'),
    })
    renderApp('/baptisms/3')

    await user.click(await screen.findByRole('button', { name: 'Ongeza aliyebatizwa' }))
    const dialog = screen.getByRole('dialog', { name: 'Ongeza aliyebatizwa' })
    await user.click(within(dialog).getByLabelText('Yupo tayari kwenye rejista'))
    await user.type(within(dialog).getByLabelText('Muumini'), 'Neema')
    await user.click(await within(dialog).findByRole('option', { name: /Neema Mushi/ }))
    const search = new URL(api.callsTo('GET /api/v1/members').at(-1)!.url).searchParams
    expect(search.getAll('status')).toEqual(['NON_MEMBER', 'INACTIVE', 'REMOVED'])
    await user.click(within(dialog).getByRole('button', { name: 'Ongeza' }))

    expect(await within(dialog).findByText('Ubatizo wa mtu huyu umesharekodiwa.')).toBeVisible()
    expect(await api.callsTo('POST /api/v1/baptism-events/3/candidates')[0].json()).toEqual({
      member_id: 41,
    })
  })

  it('lets the pastor read without changing or printing; corrections keep to the notes', async () => {
    mockApi({
      ...session(PASTOR),
      'GET /api/v1/baptism-events/3': () =>
        json(200, event({ baptized: 1, records: [record()], allowed: [] })),
    })
    renderApp('/baptisms/3')

    expect(await screen.findByText('UB-2026-0001')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Daudi Kimaro' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Ongeza aliyebatizwa' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Sahihisha taarifa' })).toBeNull()
    expect(screen.queryByRole('button', { name: /Cheti/ })).toBeNull()
  })

  it('offers only the notes once people are recorded', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/baptism-events/3': () => json(200, event({ baptized: 1, records: [record()] })),
      'PATCH /api/v1/baptism-events/3': () =>
        json(200, event({ baptized: 1, records: [record()], notes: 'Wawili' })),
    })
    renderApp('/baptisms/3')

    await user.click(await screen.findByRole('button', { name: 'Sahihisha taarifa' }))
    const dialog = screen.getByRole('dialog', { name: 'Sahihisha taarifa' })
    expect(within(dialog).queryByLabelText('Mahali')).toBeNull()
    await user.type(within(dialog).getByLabelText('Maelezo'), 'Wawili')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    expect(await screen.findByText('Wawili')).toBeVisible()
    expect(await api.callsTo('PATCH /api/v1/baptism-events/3')[0].json()).toEqual({
      notes: 'Wawili',
    })
  })
})
