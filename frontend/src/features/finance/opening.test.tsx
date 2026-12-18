import { cleanup, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'

type Permissions = Record<string, number[] | null>
const TREASURER: Permissions = { 'finance.config': null }
const PASTOR: Permissions = { 'reports.financial': null }

function session(permissions: Permissions) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ id: 1, permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

function line(
  id: number,
  name: string,
  type: 'CONFERENCE' | 'LOCAL',
  amount = '0.00',
): Schemas['OpeningLineOut'] {
  return {
    fund_account_id: id,
    code: `F${id}`,
    name_sw: name,
    name_en: name,
    fund_type: type,
    is_active: true,
    amount,
  }
}

function opening(over: Partial<Schemas['OpeningBalancesOut']> = {}): Schemas['OpeningBalancesOut'] {
  return {
    as_of_date: null,
    lines: [line(1, 'Zaka', 'CONFERENCE'), line(2, 'Majengo', 'LOCAL'), line(3, 'Mnacho', 'LOCAL')],
    conference_total: '0.00',
    local_total: '0.00',
    updated_at: null,
    updated_by_name: null,
    editable: true,
    ...over,
  }
}

afterEach(cleanup)

describe('opening balances', () => {
  it('lets the treasurer enter the day and amounts, with totals and checks', async () => {
    const user = userEvent.setup()
    const saved = opening({
      as_of_date: '2026-12-31',
      lines: [
        line(1, 'Zaka', 'CONFERENCE', '250.00'),
        line(2, 'Majengo', 'LOCAL', '1000.50'),
        line(3, 'Mnacho', 'LOCAL', '-50.00'),
      ],
      conference_total: '250.00',
      local_total: '950.50',
      updated_at: '2027-01-02T08:00:00Z',
      updated_by_name: 'Mhazini',
    })
    const api = mockApi({
      ...session(TREASURER),
      'GET /api/v1/opening-balances': [() => json(200, opening()), () => json(200, saved)],
      'PUT /api/v1/opening-balances': [() => problem(422, 'PERIOD_CLOSED'), () => json(200, saved)],
    })
    renderApp('/finance/opening-balances')

    expect(await screen.findByRole('heading', { name: 'Salio za kuanzia' })).toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Hifadhi' }))
    expect(screen.getByText('Inahitajika')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Salio hadi mwisho wa siku'), '2026-12-31')
    const majengo = screen.getByRole('textbox', { name: 'Majengo' })
    await user.clear(majengo)
    await user.type(majengo, '10,00')
    await user.click(screen.getByRole('button', { name: 'Hifadhi' }))
    expect(screen.getByText('Andika kiasi kama 15000 au 15000.50')).toBeInTheDocument()
    expect(api.callsTo('PUT /api/v1/opening-balances')).toHaveLength(0)

    await user.clear(majengo)
    await user.type(majengo, '1000.50')
    const mnacho = screen.getByRole('textbox', { name: 'Mnacho' })
    await user.clear(mnacho)
    await user.type(mnacho, '-50')
    const zaka = screen.getByRole('textbox', { name: 'Zaka' })
    await user.clear(zaka)
    await user.type(zaka, '250')
    expect(screen.getByTestId('opening-total-LOCAL')).toHaveTextContent('950.50')
    expect(screen.getByTestId('opening-total-CONFERENCE')).toHaveTextContent('250.00')

    await user.click(screen.getByRole('button', { name: 'Hifadhi' }))
    expect(await screen.findByText(/Mwezi huo umefungwa/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Hifadhi' }))
    expect(await screen.findByText('Salio za kuanzia zimehifadhiwa.')).toBeInTheDocument()

    const sent = await api.callsTo('PUT /api/v1/opening-balances')[1].json()
    expect(sent).toEqual({
      as_of_date: '2026-12-31',
      lines: [
        { fund_account_id: 1, amount: '250' },
        { fund_account_id: 2, amount: '1000.50' },
        { fund_account_id: 3, amount: '-50' },
      ],
    })
    expect(screen.getByText(/Imebadilishwa mwisho na Mhazini/)).toBeInTheDocument()
  })

  it('shows a reader the balances without fields', async () => {
    mockApi({
      ...session(PASTOR),
      'GET /api/v1/opening-balances': () =>
        json(
          200,
          opening({
            as_of_date: '2026-12-31',
            lines: [
              line(1, 'Zaka', 'CONFERENCE', '250.00'),
              line(2, 'Majengo', 'LOCAL', '1000.50'),
            ],
            editable: false,
          }),
        ),
    })
    renderApp('/finance/opening-balances')

    expect(
      await screen.findByText(/Salio za kuanzia hadi mwisho wa 31\/12\/2026/),
    ).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Hifadhi' })).not.toBeInTheDocument()
    const local = screen.getByRole('region', { name: 'Mifuko ya kanisa mahalia' })
    expect(within(local).getAllByText('1,000.50')).toHaveLength(2)
  })
})
