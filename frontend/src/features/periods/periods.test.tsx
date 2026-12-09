import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'

type Permissions = Record<string, number[] | null>
const TREASURER: Permissions = { 'periods.close': null, 'reports.financial': null }
const ADMIN: Permissions = { 'periods.reopen': null }

function session(permissions: Permissions) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

type Period = Schemas['PeriodOut']
const year = new Date().getFullYear()

function period(month: number, overrides: Partial<Period> = {}): Period {
  return {
    year,
    month,
    status: 'OPEN',
    closed_by_name: null,
    closed_at: null,
    reopened_by_name: null,
    reopened_at: null,
    reopen_reason: null,
    readiness: {
      ended: true,
      unposted_batches: 0,
      unposted_vouchers: 0,
      unbanked_conference: '0.00',
      unbanked_local: '0.00',
      ready: true,
    },
    ...overrides,
  }
}

function year12(overrides: Record<number, Partial<Period>>): Period[] {
  return Array.from({ length: 12 }, (_, i) => period(i + 1, overrides[i + 1]))
}

describe('Month close', () => {
  it('shows what stops a month closing and closes a ready one', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(TREASURER),
      'GET /api/v1/periods': [
        () =>
          json(
            200,
            year12({
              1: { status: 'CLOSED', readiness: null, closed_by_name: 'Mweka Hazina' },
              2: {
                readiness: {
                  ended: true,
                  unposted_batches: 2,
                  unposted_vouchers: 1,
                  unbanked_conference: '5800.00',
                  unbanked_local: '0.00',
                  ready: false,
                },
              },
            }),
          ),
        () =>
          json(
            200,
            year12({
              1: { status: 'CLOSED', readiness: null },
              3: { status: 'CLOSED', readiness: null, closed_by_name: 'Mweka Hazina' },
            }),
          ),
      ],
      [`POST /api/v1/periods/${year}/3/close`]: () =>
        json(200, period(3, { status: 'CLOSED', readiness: null })),
    })
    renderApp('/periods')

    const february = await screen.findByRole('listitem', { name: `Februari ${year}` })
    expect(within(february).getByText('Makundi 2 hayajachapishwa')).toBeInTheDocument()
    expect(within(february).getByText('Hati 1 ya malipo haijachapishwa')).toBeInTheDocument()
    expect(
      within(february).getByText('5,800.00 za fedha za amana hazijapelekwa benki'),
    ).toBeInTheDocument()
    expect(within(february).queryByRole('button', { name: /Funga/ })).not.toBeInTheDocument()

    const january = screen.getByRole('listitem', { name: `Januari ${year}` })
    expect(within(january).getByText('Umefungwa')).toBeInTheDocument()
    expect(within(january).getByText(/Umefungwa na Mweka Hazina/)).toBeInTheDocument()
    // Only the administrator reopens.
    expect(within(january).queryByRole('button', { name: /Fungua tena/ })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: `Funga Machi ${year}` }))
    const dialog = screen.getByRole('dialog', { name: `Funga Machi ${year}` })
    expect(within(dialog).getByText(/Msimamizi wa mfumo pekee/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Funga mwezi' }))
    expect(api.callsTo(`POST /api/v1/periods/${year}/3/close`)).toHaveLength(1)
    const march = await screen.findByRole('listitem', { name: `Machi ${year}` })
    expect(await within(march).findByText('Umefungwa')).toBeInTheDocument()
  })

  it('lets the administrator reopen a month with a reason', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(ADMIN),
      'GET /api/v1/periods': () =>
        json(200, year12({ 1: { status: 'CLOSED', readiness: null, closed_by_name: 'Mweka' } })),
      [`POST /api/v1/periods/${year}/1/reopen`]: [
        () => problem(400, 'VALIDATION_ERROR'),
        () => json(200, period(1)),
      ],
    })
    renderApp('/periods')

    await user.click(await screen.findByRole('button', { name: `Fungua tena Januari ${year}` }))
    const dialog = screen.getByRole('dialog', { name: `Fungua tena Januari ${year}` })
    expect(within(dialog).getByText(/kwa ombi la Mchungaji/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Fungua tena' }))
    expect(within(dialog).getByText('Inahitajika')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Sababu'), 'kosa')
    await user.click(within(dialog).getByRole('button', { name: 'Fungua tena' }))
    expect(await within(dialog).findByText(/Baadhi ya taarifa si sahihi/)).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Sababu'), ': Pastor asked, receipt typed wrong')
    await user.click(within(dialog).getByRole('button', { name: 'Fungua tena' }))
    expect(api.callsTo(`POST /api/v1/periods/${year}/1/reopen`)).toHaveLength(2)
    const body = await api.callsTo(`POST /api/v1/periods/${year}/1/reopen`)[1].json()
    expect(body.reason).toBe('kosa: Pastor asked, receipt typed wrong')
  })

  it('is hidden from the clerk', async () => {
    mockApi(session({ 'members.read': null }))
    renderApp('/')
    const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
    expect(within(nav).queryByRole('link', { name: 'Kufunga mwezi' })).not.toBeInTheDocument()
  })
})
