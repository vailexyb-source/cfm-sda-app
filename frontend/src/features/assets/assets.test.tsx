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

const TREASURER = { 'assets.read': null, 'assets.manage': null, 'members.read': null }
const PASTOR = { 'assets.read': null, 'assets.dispose_approve': null, 'members.read': null }
const CUSTODIAN = { 'assets.read': null, 'assets.update_custody': null }

const CATEGORIES: Schemas['CategoryOut'][] = [
  { id: 3, code: 'MUS', name: 'Vyombo vya muziki', is_active: true },
  { id: 4, code: 'ELE', name: 'Elektroniki', is_active: true },
]

function item(overrides: Partial<Schemas['AssetListItem']> = {}): Schemas['AssetListItem'] {
  return {
    id: 7,
    asset_tag: 'MKG-MUS-0001',
    name: 'Kinanda Yamaha',
    category: { id: 3, name: 'Vyombo vya muziki' },
    department: { id: 2, name_sw: 'Kwaya', name_en: 'Choir' },
    location: 'Kanisani',
    quantity: 1,
    cost: '1250000.00',
    custodian: { id: 40, name: 'Anna Mollel' },
    condition: 'GOOD',
    status: 'ACTIVE',
    expiry_date: null,
    expiry_type: null,
    expires_in_days: null,
    ...overrides,
  }
}

function asset(overrides: Partial<Schemas['AssetOut']> = {}): Schemas['AssetOut'] {
  return {
    ...item(),
    description: null,
    serial_no: null,
    acquisition_date: '2025-01-10',
    acquisition_method: 'PURCHASE',
    supplier_or_donor: null,
    created_at: '2026-12-01T08:00:00Z',
    created_by_name: 'Mhazini',
    events: [
      {
        id: 1,
        event_type: 'CREATED',
        old_value: null,
        new_value: 'MKG-MUS-0001',
        note: null,
        event_date: '2026-12-01',
        created_by_name: 'Mhazini',
        created_at: '2026-12-01T08:00:00Z',
      },
    ],
    disposals: [],
    allowed: ['edit', 'dispose'],
    expiry_alert_days: 30,
    ...overrides,
  }
}

function disposal(overrides: Partial<Schemas['DisposalOut']> = {}): Schemas['DisposalOut'] {
  return {
    id: 9,
    asset_id: 7,
    asset_tag: 'MKG-MUS-0001',
    asset_name: 'Kinanda Yamaha',
    method: 'SALE',
    reason: 'Kimechakaa',
    expected_proceeds: '50000.00',
    status: 'REQUESTED',
    requested_by_name: 'Mhazini',
    requested_at: '2026-12-10T08:00:00Z',
    decided_by_name: null,
    decided_at: null,
    decision_comment: null,
    board_minute_ref: null,
    disposal_date: null,
    actual_proceeds: null,
    buyer_recipient: null,
    cancel_reason: null,
    closed_at: null,
    allowed: [],
    ...overrides,
  }
}

describe('Assets', () => {
  it('lists the register with expiry badges and the total value', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(TREASURER),
      'GET /api/v1/asset-categories': () => json(200, CATEGORIES),
      'GET /api/v1/assets': () =>
        json(200, {
          items: [
            item(),
            item({
              id: 8,
              asset_tag: 'MKG-ELE-0001',
              name: 'Projekta',
              cost: '750000.00',
              expiry_date: '2026-12-20',
              expiry_type: 'WARRANTY',
              expires_in_days: 6,
            }),
            item({
              id: 9,
              asset_tag: 'MKG-ELE-0002',
              name: 'Kipaza sauti',
              cost: null,
              expiry_date: '2026-11-30',
              expiry_type: 'INSURANCE',
              expires_in_days: -14,
            }),
          ],
          total_cost: '2000000.00',
          expiry_alert_days: 30,
        }),
    })
    renderApp('/assets')

    expect(await screen.findByText('Dhamana inaisha baada ya siku 6')).toBeVisible()
    expect(screen.getByText('Bima iliisha 30/11/2026')).toBeVisible()
    expect(screen.getByTestId('asset-total')).toHaveTextContent('Mali 3, thamani yote')
    expect(screen.getByText('2,000,000.00')).toBeVisible()
    const first = new URL(api.callsTo('GET /api/v1/assets')[0].url).searchParams
    expect(first.getAll('status')).toEqual(['ACTIVE', 'UNDER_REPAIR', 'LOST', 'PENDING_DISPOSAL'])

    await user.click(screen.getByLabelText('Zinazoisha ndani ya siku 30 au zilizokwisha'))
    const last = new URL(api.callsTo('GET /api/v1/assets').at(-1)!.url).searchParams
    expect(last.get('expiring')).toBe('true')
  })

  it('registers an asset; an expiry date needs what expires', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(TREASURER),
      'GET /api/v1/asset-categories': () => json(200, CATEGORIES),
      'GET /api/v1/departments': () => json(200, []),
      'GET /api/v1/assets': () => json(200, { items: [], total_cost: '0', expiry_alert_days: 30 }),
      'POST /api/v1/assets': () => json(201, asset()),
      'GET /api/v1/assets/7': () => json(200, asset()),
    })
    renderApp('/assets')

    await user.click(await screen.findByRole('button', { name: 'Sajili mali' }))
    const dialog = screen.getByRole('dialog', { name: 'Sajili mali' })
    await user.type(within(dialog).getByLabelText('Tarehe ya kuisha'), '2027-06-30')
    await user.click(within(dialog).getByRole('button', { name: 'Sajili' }))
    expect(within(dialog).getAllByText('Inahitajika')).toHaveLength(3)
    expect(api.callsTo('POST /api/v1/assets')).toHaveLength(0)

    await user.type(within(dialog).getByLabelText('Jina'), 'Kinanda Yamaha')
    await user.selectOptions(within(dialog).getByLabelText('Kundi'), 'Vyombo vya muziki')
    await user.selectOptions(within(dialog).getByLabelText('Kinachoisha'), 'Dhamana')
    await user.type(within(dialog).getByLabelText('Gharama au thamani (TZS)'), '1250000')
    await user.click(within(dialog).getByRole('button', { name: 'Sajili' }))

    expect(await screen.findByRole('heading', { name: 'Kinanda Yamaha' })).toBeVisible()
    const body = await api.callsTo('POST /api/v1/assets')[0].json()
    expect(body).toMatchObject({
      name: 'Kinanda Yamaha',
      category_id: 3,
      acquisition_method: 'PURCHASE',
      cost: '1250000',
      expiry_date: '2027-06-30',
      expiry_type: 'WARRANTY',
      quantity: 1,
      custodian_member_id: null,
    })
  })

  it('requests a disposal, which the pastor approves with the board minute', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(TREASURER),
      'GET /api/v1/assets/7': () => json(200, asset()),
      'POST /api/v1/assets/7/disposals': () => json(201, disposal()),
    })
    renderApp('/assets/7')

    await user.click(await screen.findByRole('button', { name: 'Omba kuondoa' }))
    const dialog = screen.getByRole('dialog', { name: 'Omba kuondoa' })
    await user.selectOptions(within(dialog).getByLabelText('Njia'), 'Kuuza')
    await user.type(within(dialog).getByLabelText('Sababu'), 'Kimechakaa')
    await user.type(within(dialog).getByLabelText('Mapato yanayotarajiwa (TZS)'), '50000')
    await user.click(within(dialog).getByRole('button', { name: 'Omba kuondoa' }))
    await expect.poll(() => api.callsTo('POST /api/v1/assets/7/disposals').length).toBe(1)
    expect(await api.callsTo('POST /api/v1/assets/7/disposals')[0].json()).toEqual({
      method: 'SALE',
      reason: 'Kimechakaa',
      expected_proceeds: '50000',
    })
  })

  it('lets the pastor approve only with the board minute', async () => {
    const user = userEvent.setup()
    const waiting = disposal({ allowed: ['approve', 'reject'] })
    const api = mockApi({
      ...session(PASTOR),
      'GET /api/v1/asset-disposals': () => json(200, [waiting]),
      'POST /api/v1/asset-disposals/9/approve': () => problem(409, 'DISPOSAL_WRONG_STATUS'),
    })
    renderApp('/asset-disposals')

    await user.click(await screen.findByRole('button', { name: 'Idhinisha' }))
    const dialog = screen.getByRole('dialog', { name: 'Idhinisha' })
    await user.click(within(dialog).getByRole('button', { name: 'Idhinisha' }))
    expect(within(dialog).getByText('Inahitajika')).toBeVisible()
    await user.type(within(dialog).getByLabelText('Kumbukumbu ya bodi'), 'Bodi 9')
    await user.click(within(dialog).getByRole('button', { name: 'Idhinisha' }))
    expect(await within(dialog).findByText('Uondoaji huu haupo kwenye hatua hiyo.')).toBeVisible()
    expect(await api.callsTo('POST /api/v1/asset-disposals/9/approve')[0].json()).toEqual({
      board_minute_ref: 'Bodi 9',
      comment: null,
    })
  })

  it('gives the custodian only condition and location', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session(CUSTODIAN),
      'GET /api/v1/assets/7': () => json(200, asset({ allowed: ['edit_custody'] })),
      'PATCH /api/v1/assets/7': () => json(200, asset({ allowed: ['edit_custody'] })),
    })
    renderApp('/assets/7')

    expect(await screen.findByRole('heading', { name: 'Kinanda Yamaha' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Badilisha taarifa' })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Badilisha hali au mahali' }))
    const dialog = screen.getByRole('dialog', { name: 'Badilisha hali au mahali' })
    await user.selectOptions(within(dialog).getByLabelText('Hali'), 'Mbaya')
    await user.type(within(dialog).getByLabelText('Maelezo kwa historia'), 'Imevunjika')
    await user.click(within(dialog).getByRole('button', { name: 'Hifadhi' }))
    await expect.poll(() => api.callsTo('PATCH /api/v1/assets/7').length).toBe(1)
    expect(await api.callsTo('PATCH /api/v1/assets/7')[0].json()).toEqual({
      condition: 'POOR',
      location: 'Kanisani',
      note: 'Imevunjika',
    })
  })
})

describe('Disposed asset', () => {
  it('shows its history and offers nothing to change', async () => {
    mockApi({
      ...session(TREASURER),
      'GET /api/v1/assets/8': () =>
        json(
          200,
          asset({
            id: 8,
            status: 'DISPOSED',
            allowed: [],
            events: [
              {
                id: 5,
                event_type: 'STATUS',
                old_value: 'PENDING_DISPOSAL',
                new_value: 'DISPOSED',
                note: null,
                event_date: '2026-12-12',
                created_by_name: 'Mhazini',
                created_at: '2026-12-12T08:00:00Z',
              },
            ],
          }),
        ),
    })
    renderApp('/assets/8')

    expect(await screen.findByText(/Inasubiri kuondolewa → Imeondolewa/)).toBeVisible()
    expect(screen.getByText(/haibadiliki tena/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Badilisha taarifa' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Omba kuondoa' })).toBeNull()
  })
})
