import { screen, waitFor, within } from '@testing-library/react'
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

const CLERK = { 'leadership.manage': null, 'members.read': null }

function position(overrides: Partial<Schemas['PositionOut']>): Schemas['PositionOut'] {
  return {
    id: 1,
    department_id: null,
    department_code: null,
    department_name_sw: null,
    department_name_en: null,
    code: 'HEAD_ELDER',
    title_sw: 'Mzee Kiongozi',
    title_en: 'Head Elder',
    is_head: false,
    max_holders: 1,
    display_order: 1,
    is_active: true,
    ...overrides,
  }
}

const POSITIONS = [
  position({}),
  position({
    id: 2,
    department_id: 6,
    department_code: 'KWAYA',
    department_name_sw: 'Kwaya',
    department_name_en: 'Choir',
    code: 'LEADER',
    title_sw: 'Kiongozi',
    title_en: 'Leader',
    is_head: true,
  }),
]

function appointment(overrides: Partial<Schemas['AppointmentOut']>): Schemas['AppointmentOut'] {
  return {
    id: 7,
    term_id: 3,
    term_year: 2027,
    term_status: 'CURRENT',
    position_id: 2,
    position_code: 'LEADER',
    title_sw: 'Kiongozi',
    title_en: 'Leader',
    is_head: true,
    department_id: 6,
    department_code: 'KWAYA',
    department_name_sw: 'Kwaya',
    department_name_en: 'Choir',
    member_id: 40,
    member_no: 'MKG-00040',
    member_name: 'Anna Mollel',
    member_status: 'ACTIVE',
    start_date: '2027-01-01',
    end_date: null,
    status: 'ACTIVE',
    end_reason: null,
    board_minute_ref: null,
    replaces_id: null,
    allowed: [],
    ...overrides,
  }
}

function term(overrides: Partial<Schemas['TermDetail']> = {}): Schemas['TermDetail'] {
  return {
    id: 3,
    term_year: 2027,
    start_date: '2027-01-01',
    end_date: '2027-12-31',
    election_date: null,
    board_minute_ref: null,
    status: 'DRAFT',
    active_appointments: 0,
    allowed: [],
    appointments: [],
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

describe('Leadership', () => {
  it('lets the clerk appoint an active member in a draft', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/leadership-terms/3': () =>
        json(200, term({ allowed: ['edit', 'appoint', 'activate', 'copy'] })),
      'GET /api/v1/positions': () => json(200, POSITIONS),
      'GET /api/v1/members': () => json(200, found({ id: 41, name: 'Baraka Mushi' })),
      'POST /api/v1/leadership-terms/3/appointments': () =>
        json(201, appointment({ id: 9, member_id: 41, position_id: 1 })),
    })
    renderApp('/leadership/3')

    const offices = await screen.findByRole('region', { name: 'Maafisa wa kanisa' })
    expect(within(offices).getByText('Nafasi iko wazi')).toBeInTheDocument()
    await user.click(within(offices).getByRole('button', { name: 'Weka Mzee Kiongozi' }))
    const dialog = screen.getByRole('dialog', { name: 'Weka Mzee Kiongozi' })
    await user.click(within(dialog).getByRole('button', { name: 'Weka' }))
    expect(within(dialog).getByText('Inahitajika')).toBeInTheDocument()
    expect(api.callsTo('POST /api/v1/leadership-terms/3/appointments')).toHaveLength(0)

    await user.type(within(dialog).getByLabelText('Muumini'), 'Bar')
    await waitFor(() => {
      const search = new URL(api.callsTo('GET /api/v1/members').at(-1)!.url).searchParams
      expect([search.get('q'), search.get('status')]).toEqual(['Bar', 'ACTIVE'])
    })
    await user.click(await within(dialog).findByRole('option', { name: /Baraka Mushi/ }))
    await user.click(within(dialog).getByRole('button', { name: 'Weka' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/leadership-terms/3/appointments')[0].json()
    expect(body).toEqual({
      position_id: 1,
      member_id: 41,
      start_date: null,
      board_minute_ref: null,
    })
  })

  it('records a mid-term replacement with its successor and reason', async () => {
    const user = userEvent.setup()
    const leader = appointment({ allowed: ['end'] })
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/leadership-terms/3': () =>
        json(
          200,
          term({
            status: 'CURRENT',
            allowed: ['edit', 'appoint', 'close'],
            appointments: [leader],
          }),
        ),
      'GET /api/v1/positions': () => json(200, POSITIONS),
      'GET /api/v1/members': () => json(200, found({ id: 42, name: 'Neema Kimaro' })),
      'POST /api/v1/appointments/7/end': [
        () => problem(422, 'END_DATE_IN_FUTURE'),
        () => json(200, [leader]),
      ],
    })
    renderApp('/leadership/3')

    // The department summary names its leader.
    const kwaya = (await screen.findByText('Kwaya')).closest('details')!
    expect(within(kwaya).getAllByText('Anna Mollel')[0]).toBeInTheDocument()
    await user.click(within(kwaya).getByText('Kwaya'))
    await user.click(within(kwaya).getByRole('button', { name: 'Ameacha nafasi' }))
    const dialog = screen.getByRole('dialog', { name: 'Anna Mollel anaacha nafasi' })
    await user.click(within(dialog).getByLabelText('Amebadilishwa na mwingine'))
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    expect(within(dialog).getAllByText('Inahitajika')).toHaveLength(2)
    expect(api.callsTo('POST /api/v1/appointments/7/end')).toHaveLength(0)

    await user.type(within(dialog).getByLabelText('Anayemrithi'), 'Nee')
    await user.click(await within(dialog).findByRole('option', { name: /Neema Kimaro/ }))
    await user.type(within(dialog).getByLabelText('Sababu'), 'Amehamia Arusha')
    await user.clear(within(dialog).getByLabelText('Siku yake ya mwisho'))
    await user.type(within(dialog).getByLabelText('Siku yake ya mwisho'), '2027-03-31')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    expect(
      await within(dialog).findByText('Siku ya mwisho haiwezi kuwa ya baadaye.'),
    ).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    const body = await api.callsTo('POST /api/v1/appointments/7/end')[1].json()
    expect(body).toEqual({
      status: 'REPLACED',
      end_date: '2027-03-31',
      reason: 'Amehamia Arusha',
      board_minute_ref: null,
      replacement_member_id: 42,
    })
  })

  it('copies last year into a draft and lists who was left out', async () => {
    const user = userEvent.setup()
    const draft = term({ id: 4, term_year: 2028, allowed: ['edit', 'appoint', 'activate', 'copy'] })
    const api = mockApi({
      ...session(CLERK),
      'GET /api/v1/leadership-terms/4': () => json(200, draft),
      'GET /api/v1/leadership-terms': () => json(200, [draft, term({ status: 'CURRENT' })]),
      'GET /api/v1/positions': () => json(200, POSITIONS),
      'POST /api/v1/leadership-terms/4/copy-from/3': () =>
        json(200, {
          term: draft,
          skipped: [
            {
              member_name: 'Yohana Lema',
              title_sw: 'Mzee Kiongozi',
              title_en: 'Head Elder',
              reason: 'MEMBER_NOT_ACTIVE',
            },
          ],
        }),
    })
    renderApp('/leadership/4')

    await user.click(await screen.findByRole('button', { name: 'Nakili kutoka mwaka mwingine' }))
    const dialog = screen.getByRole('dialog')
    await user.selectOptions(within(dialog).getByLabelText('Nakili kutoka'), 'Uongozi 2027')
    await user.click(within(dialog).getByRole('button', { name: 'Nakili kutoka mwaka mwingine' }))

    expect(
      await screen.findByText(/Yohana Lema — Mzee Kiongozi: si muumini hai tena/),
    ).toBeVisible()
    expect(api.callsTo('POST /api/v1/leadership-terms/4/copy-from/3')).toHaveLength(1)
  })

  it('shows leaders read-only to someone who does not manage leadership', async () => {
    mockApi({
      ...session({ 'receipts.verify': null }),
      'GET /api/v1/leadership-terms/3': () =>
        json(200, term({ status: 'CURRENT', appointments: [appointment({})] })),
      'GET /api/v1/positions': () => json(200, POSITIONS),
    })
    renderApp('/leadership/3')

    const kwaya = (await screen.findByText('Kwaya')).closest('details')!
    expect(within(kwaya).getAllByText('Anna Mollel')[0]).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Weka|Ameacha|Anzisha|Hariri/ })).toBeNull()
    expect(screen.queryByRole('link', { name: 'Anna Mollel' })).toBeNull()
  })
})
