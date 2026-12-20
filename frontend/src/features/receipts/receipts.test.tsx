import { cleanup, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { draftKey, fingerprint, writeDraft } from '../../lib/drafts'
import { findMainMenu, json, makeMe, mockApi, renderApp, tokens } from '../../test/api'
import { lastSabbath, toGridRow, withTrailingBlank } from './grid'

type Permissions = Record<string, number[] | null>
const DEACON: Permissions = { 'receipts.write': null, 'receipts.verify': null }
const TREASURER: Permissions = {
  'receipts.write': null,
  'receipts.verify': null,
  'receipts.post': null,
  'receipts.void': null,
}

function session(permissions: Permissions, id = 1) {
  return {
    'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
    'GET /api/v1/me': () => json(200, makeMe({ id, permissions })),
    'GET /api/v1/health': () => json(200, { status: 'ok' }),
  }
}

const CATEGORIES: Schemas['GridCategory'][] = [
  {
    id: 2,
    code: 'SADAKA_PAMOJA',
    name_sw: 'Sadaka ya Pamoja',
    name_en: 'Combined',
    grid_group: 'CONFERENCE',
  },
  { id: 7, code: 'KWAYA', name_sw: 'Kwaya', name_en: 'Choir', grid_group: 'LOCAL' },
]

const ZERO_TOTALS: Schemas['BatchTotals'] = {
  receipts: 0,
  total: '0.00',
  conference: '0.00',
  local: '0.00',
  cash: '0.00',
  difference: null,
  by_category: {},
}

function batch(overrides: Partial<Schemas['BatchDetail']> = {}): Schemas['BatchDetail'] {
  return {
    id: 5,
    week_ending_date: '2026-12-05',
    batch_type: 'SABBATH',
    description: null,
    status: 'DRAFT',
    cash_counted: null,
    count_details: null,
    prepared_by: 1,
    prepared_by_name: 'Shemasi Mkuu',
    submitted_at: null,
    verified_by: null,
    verified_by_name: null,
    verified_at: null,
    posted_by_name: null,
    posted_at: null,
    rejection_reason: null,
    created_at: '2026-12-05T10:00:00Z',
    totals: ZERO_TOTALS,
    categories: CATEGORIES,
    receipts: [],
    ...overrides,
  }
}

function receipt(overrides: Partial<Schemas['ReceiptOut']> = {}): Schemas['ReceiptOut'] {
  return {
    id: 40,
    line_no: 1,
    receipt_no: 'A-000012',
    giver_type: 'MEMBER',
    member_id: 9,
    household_id: null,
    giver_name: 'Neema Kisanga',
    payment_method: 'CASH',
    payment_ref: null,
    lines: { '2': '10000.00' },
    total_amount: '10000.00',
    conference_total: '5800.00',
    local_total: '4200.00',
    status: 'ACTIVE',
    void_reason: null,
    voided_at: null,
    voided_by_name: null,
    ...overrides,
  }
}

const SAVED_TOTALS = {
  ...ZERO_TOTALS,
  receipts: 1,
  total: '10000.00',
  conference: '5800.00',
  local: '4200.00',
  cash: '10000.00',
  by_category: { '2': '10000.00' },
}

describe('grid helpers', () => {
  it('finds the last Sabbath', () => {
    expect(lastSabbath('2026-12-05')).toBe('2026-12-05') // a Saturday
    expect(lastSabbath('2026-12-08')).toBe('2026-12-05')
    expect(lastSabbath('2026-12-04')).toBe('2026-11-28')
  })

  it('sends only the amounts typed, without thousands separators', () => {
    const [row] = withTrailingBlank([])
    const sent = toGridRow({
      ...row,
      giver_type: 'VISITOR',
      giver_name: ' Mgeni Juma ',
      member_id: 3,
      lines: { '2': '1,500', '7': '', '9': '0' },
    })
    expect(sent).toMatchObject({
      giver_type: 'VISITOR',
      giver_name: 'Mgeni Juma',
      member_id: null,
      receipt_no: null,
      lines: { '2': '1500' },
    })
  })
})

describe('batches list', () => {
  it('shows the batches and opens a new one on the last Sabbath', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(DEACON),
      'GET /api/v1/batches': () =>
        json(200, {
          items: [batch({ status: 'POSTED', totals: SAVED_TOTALS })],
          total: 1,
          page: 1,
          page_size: 25,
        }),
      'POST /api/v1/batches': () => json(201, batch({ id: 6 })),
      'GET /api/v1/batches/6': () => json(200, batch({ id: 6 })),
    })
    const { router } = renderApp('/receipts')
    const nav = await findMainMenu()
    expect(within(nav).getByRole('link', { name: 'Michango ya wiki' })).toBeInTheDocument()
    expect(await screen.findByRole('link', { name: '05/12/2026' })).toBeInTheDocument()
    expect(screen.getByText('10,000.00')).toBeInTheDocument()
    expect(within(screen.getByRole('table')).getByText('Imechapishwa')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Kundi jipya' }))
    const dialog = screen.getByRole('dialog', { name: 'Kundi jipya' })
    const date = within(dialog).getByLabelText('Tarehe ya mwisho wa wiki')
    expect(new Date(`${(date as HTMLInputElement).value}T12:00:00Z`).getUTCDay()).toBe(6)
    await user.click(within(dialog).getByRole('button', { name: 'Endelea' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/receipts/6'))
    const body = (await api.callsTo('POST /api/v1/batches')[0].json()) as Record<string, unknown>
    expect(body).toMatchObject({ batch_type: 'SABBATH', description: null })
  })

  it('is hidden from those who do not handle receipts', async () => {
    mockApi(session({ 'members.read': null }))
    renderApp('/')
    const nav = await findMainMenu()
    expect(within(nav).queryByRole('link', { name: 'Michango ya wiki' })).not.toBeInTheDocument()
  })
})

describe('the weekly grid', () => {
  it('enters a receipt for a member chosen by name and saves the grid', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(DEACON),
      'GET /api/v1/batches/5': () => json(200, batch()),
      'GET /api/v1/receipts/givers': () =>
        json(200, [{ giver_type: 'MEMBER', id: 9, name: 'Neema Kisanga', detail: 'M-0009' }]),
      'PUT /api/v1/batches/5/receipts': () =>
        json(200, batch({ receipts: [receipt()], totals: SAVED_TOTALS })),
    })
    renderApp('/receipts/5')
    const giver = await screen.findByRole('combobox', { name: 'Mtoaji, safu 1' })
    await user.type(giver, 'Nee')
    await user.click(await screen.findByRole('option', { name: /Neema Kisanga/ }))
    expect(giver).toHaveValue('Neema Kisanga')

    const amount = screen.getByLabelText('Sadaka ya Pamoja, safu 1')
    await user.type(amount, '10000{Enter}')
    // Enter moves down the column, opening a new row.
    await waitFor(() => expect(screen.getByLabelText('Sadaka ya Pamoja, safu 2')).toHaveFocus())
    expect(screen.getByText('Kuna mabadiliko ambayo hayajahifadhiwa.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Wasilisha kwa uhakiki' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Hifadhi gridi' }))
    expect(await screen.findByText('Imehifadhiwa.')).toBeInTheDocument()
    const sent = (await api.callsTo('PUT /api/v1/batches/5/receipts')[0].json()) as {
      rows: Record<string, unknown>[]
    }
    expect(sent.rows).toHaveLength(1) // the empty row at the bottom is not sent
    expect(sent.rows[0]).toMatchObject({
      id: null,
      giver_type: 'MEMBER',
      member_id: 9,
      payment_method: 'CASH',
      lines: { '2': '10000' },
    })
    // The server's number and totals replace what was typed.
    expect(screen.getByLabelText('Namba ya risiti, safu 1')).toHaveValue('A-000012')
    expect(screen.getByTestId('batch-total')).toHaveTextContent('10,000.00')
    expect(screen.getByRole('button', { name: 'Wasilisha kwa uhakiki' })).toBeEnabled()
  })

  it('points at the row the server refused', async () => {
    const user = userEvent.setup()
    mockApi({
      ...session(DEACON),
      'GET /api/v1/batches/5': () => json(200, batch({ receipts: [receipt()] })),
      'PUT /api/v1/batches/5/receipts': () =>
        json(422, {
          type: 'about:blank',
          title: 'Choose the member',
          status: 422,
          code: 'GIVER_REQUIRED',
          row: 2,
        }),
    })
    renderApp('/receipts/5')
    await user.type(await screen.findByLabelText('Kwaya, safu 2'), '300')
    await user.click(screen.getByRole('button', { name: 'Hifadhi gridi' }))
    expect(
      await screen.findByText('Safu 2: Chagua mtoaji kutoka kwenye orodha.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Mtoaji, safu 2' })).toHaveAttribute(
      'aria-invalid',
      'true',
    )
  })

  it('refuses amounts with more than two decimals before sending', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(DEACON),
      'GET /api/v1/batches/5': () => json(200, batch()),
    })
    renderApp('/receipts/5')
    await user.type(await screen.findByLabelText('Kwaya, safu 1'), '10.005')
    expect(screen.getByLabelText('Kwaya, safu 1')).toHaveAttribute('aria-invalid', 'true')
    await user.click(screen.getByRole('button', { name: 'Hifadhi gridi' }))
    expect(
      await screen.findByText('Rekebisha viasi vilivyowekwa alama nyekundu.'),
    ).toBeInTheDocument()
    expect(api.callsTo('PUT /api/v1/batches/5/receipts')).toHaveLength(0)
  })
})

describe('rows kept on this device (G25)', () => {
  const KEY = draftKey(1, 'batch.5')
  const drafts = () => Object.keys(localStorage).filter((k) => k.startsWith('cfm.draft.'))

  it('brings unsaved rows back after a reload and forgets them once saved', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(DEACON),
      'GET /api/v1/batches/5': () => json(200, batch()),
      'PUT /api/v1/batches/5/receipts': () =>
        json(200, batch({ receipts: [receipt()], totals: SAVED_TOTALS })),
    })
    renderApp('/receipts/5')
    await user.type(await screen.findByLabelText('Kwaya, safu 1'), '300')
    expect(drafts()).toEqual([KEY])

    cleanup() // the power goes off; the page opens again
    renderApp('/receipts/5')
    expect(await screen.findByText(/Safu 1 iliyoandikwa kwenye kifaa hiki/)).toBeInTheDocument()
    expect(screen.getByLabelText('Kwaya, safu 1')).toHaveValue('300')
    expect(screen.getByRole('button', { name: 'Wasilisha kwa uhakiki' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Hifadhi gridi' }))
    expect(await screen.findByText('Imehifadhiwa.')).toBeInTheDocument()
    const sent = (await api.callsTo('PUT /api/v1/batches/5/receipts')[0].json()) as {
      rows: { lines: Record<string, string> }[]
    }
    expect(sent.rows[0].lines).toEqual({ '7': '300' })
    expect(drafts()).toEqual([])
    expect(screen.queryByText(/iliyoandikwa kwenye kifaa hiki/)).not.toBeInTheDocument()
  })

  it('offers, without restoring, rows typed before someone else saved the batch', async () => {
    const user = userEvent.setup()
    const theirs = receipt()
    mockApi({
      ...session(DEACON),
      'GET /api/v1/batches/5': () => json(200, batch({ receipts: [theirs] })),
    })
    const mine = { ...withTrailingBlank([])[0], lines: { '7': '450' } }
    writeDraft(KEY, fingerprint([]), [mine])
    renderApp('/receipts/5')
    expect(await screen.findByText(/kundi limehifadhiwa tangu hapo/)).toBeInTheDocument()
    expect(screen.getByLabelText('Namba ya risiti, safu 1')).toHaveValue('A-000012')

    await user.click(screen.getByRole('button', { name: 'Rudisha' }))
    expect(screen.getByLabelText('Kwaya, safu 1')).toHaveValue('450')
    expect(screen.getByText(/imerudishwa kwenye jedwali/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Ondoa' }))
    expect(screen.getByLabelText('Namba ya risiti, safu 1')).toHaveValue('A-000012')
    expect(drafts()).toEqual([])
  })

  it('says so when the batch can no longer take the rows', async () => {
    const user = userEvent.setup()
    mockApi({
      ...session(DEACON),
      'GET /api/v1/batches/5': () =>
        json(200, batch({ status: 'SUBMITTED', receipts: [receipt()], totals: SAVED_TOTALS })),
    })
    writeDraft(KEY, 'old', [{ ...withTrailingBlank([])[0], lines: { '7': '450' } }])
    renderApp('/receipts/5')
    expect(await screen.findByText(/haiwezi kurudishwa/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Funga' }))
    expect(drafts()).toEqual([])
  })

  it('forgets them when the user signs out', async () => {
    const user = userEvent.setup()
    mockApi({
      ...session(DEACON),
      'GET /api/v1/batches/5': () => json(200, batch()),
      'POST /api/v1/auth/logout': () => new Response(null, { status: 204 }),
    })
    writeDraft(draftKey(2, 'batch.5'), 'x', [])
    renderApp('/receipts/5')
    await user.type(await screen.findByLabelText('Kwaya, safu 1'), '300')
    await user.click(screen.getByRole('button', { name: /^Akaunti yangu/ }))
    await user.click(screen.getByRole('button', { name: 'Toka' }))
    await waitFor(() => expect(drafts()).toEqual([draftKey(2, 'batch.5')])) // only user 1's
  })
})

describe('counting and checking', () => {
  it('counts the cash by denomination', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(DEACON),
      'GET /api/v1/batches/5': () =>
        json(200, batch({ receipts: [receipt()], totals: SAVED_TOTALS })),
      'PUT /api/v1/batches/5/cash-count': () =>
        json(
          200,
          batch({
            receipts: [receipt()],
            cash_counted: '9500.00',
            count_details: { '5000': 1, '2000': 2, '500': 1 },
            totals: { ...SAVED_TOTALS, difference: '-500.00' },
          }),
        ),
    })
    renderApp('/receipts/5')
    await user.type(await screen.findByLabelText('Idadi ya 5,000'), '1')
    await user.type(screen.getByLabelText('Idadi ya 2,000'), '2')
    await user.type(screen.getByLabelText('Idadi ya 500'), '1')
    expect(screen.getByTestId('cash-counted')).toHaveTextContent('9,500.00')
    await user.click(screen.getByRole('button', { name: 'Hifadhi hesabu' }))
    await waitFor(() => expect(screen.getByTestId('cash-difference')).toHaveTextContent('-500.00'))
    const sent = (await api.callsTo('PUT /api/v1/batches/5/cash-count')[0].json()) as unknown
    expect(sent).toEqual({ count_details: { '5000': 1, '2000': 2, '500': 1 } })
  })

  it('lets someone other than the preparer verify, explaining a difference', async () => {
    const user = userEvent.setup()
    const submitted = batch({
      status: 'SUBMITTED',
      receipts: [receipt()],
      cash_counted: '9500.00',
      totals: { ...SAVED_TOTALS, difference: '-500.00' },
    })
    const api = mockApi({
      ...session(DEACON, 2),
      'GET /api/v1/batches/5': () => json(200, submitted),
      'POST /api/v1/batches/5/verify': () =>
        json(200, { ...submitted, status: 'VERIFIED', verified_by_name: 'Mhazini' }),
    })
    renderApp('/receipts/5')
    // A submitted batch is read only.
    expect(await screen.findByText('A-000012')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Hifadhi gridi' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Hakiki' }))
    const dialog = screen.getByRole('dialog', { name: 'Hakiki' })
    expect(within(dialog).getByText(/tofauti.*-500\.00/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Hakiki' }))
    expect(within(dialog).getByText('Inahitajika')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Sababu'), 'Shilingi 500 ilipotea')
    await user.click(within(dialog).getByRole('button', { name: 'Hakiki' }))
    await waitFor(() => expect(screen.getByText('Imehakikiwa')).toBeInTheDocument())
    const sent = (await api.callsTo('POST /api/v1/batches/5/verify')[0].json()) as unknown
    expect(sent).toEqual({ note: 'Shilingi 500 ilipotea' })
  })

  it('does not offer verification to the preparer', async () => {
    mockApi({
      ...session(DEACON, 1),
      'GET /api/v1/batches/5': () =>
        json(200, batch({ status: 'SUBMITTED', receipts: [receipt()] })),
    })
    renderApp('/receipts/5')
    expect(
      await screen.findByText('Uliandaa kundi hili: mtu mwingine ndiye atakayelihakiki.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Hakiki' })).not.toBeInTheDocument()
  })

  it('posts a verified batch and voids a posted receipt with a reason', async () => {
    const user = userEvent.setup()
    const verified = batch({ status: 'VERIFIED', receipts: [receipt()], totals: SAVED_TOTALS })
    const posted = { ...verified, status: 'POSTED' as const, posted_by_name: 'Mhazini' }
    const api = mockApi({
      ...session(TREASURER, 3),
      'GET /api/v1/batches/5': () => json(200, verified),
      'POST /api/v1/batches/5/post': () => json(200, posted),
      'POST /api/v1/receipts/40/void': () =>
        json(200, {
          ...posted,
          receipts: [receipt({ status: 'VOID', voided_by_name: 'Mhazini' })],
          totals: ZERO_TOTALS,
        }),
    })
    renderApp('/receipts/5')
    await user.click(await screen.findByRole('button', { name: 'Chapisha' }))
    await user.click(await screen.findByRole('button', { name: 'Batilisha' }))
    const dialog = screen.getByRole('dialog', { name: 'Batilisha risiti A-000012' })
    await user.type(within(dialog).getByLabelText('Sababu'), 'Imeandikwa mara mbili')
    await user.click(within(dialog).getByRole('button', { name: 'Batilisha' }))
    expect(await screen.findByText('Imebatilishwa (Mhazini)')).toBeInTheDocument()
    expect(screen.getByTestId('batch-total')).toHaveTextContent('0.00')
    const sent = (await api.callsTo('POST /api/v1/receipts/40/void')[0].json()) as unknown
    expect(sent).toEqual({ reason: 'Imeandikwa mara mbili' })
    cleanup()
  })
})
