import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { Schemas } from '../../api/client'
import { json, makeMe, mockApi, renderApp, tokens } from '../../test/api'

const session = {
  'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
  'GET /api/v1/me': () => json(200, makeMe({ permissions: { 'assets.manage': null } })),
  'GET /api/v1/health': () => json(200, { status: 'ok' }),
}

function note(id: number, title: string, read = false): Schemas['NotificationOut'] {
  return {
    id,
    type: 'ASSET_EXPIRING',
    title,
    body: null,
    link: `/assets/${id}`,
    read_at: read ? '2026-12-15T06:00:00' : null,
    created_at: '2026-12-16T03:00:00',
  }
}

const LIST = {
  items: [
    note(7, 'Bima ya Gari la kanisa (MKG-VEH-0001) inaisha 20/12/2026'),
    note(8, 'Leseni ya Jenereta (MKG-ELE-0002) imekwisha tangu 01/12/2026', true),
  ],
  unread: 1,
}

describe('Arifa', () => {
  it('shows the unread count in the header and lists the notifications', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      ...session,
      'GET /api/v1/notifications': () => json(200, LIST),
      'POST /api/v1/notifications/read-all': () => new Response(null, { status: 204 }),
      'POST /api/v1/notifications/7/read': () => json(200, note(7, 'x', true)),
    })
    renderApp('/notifications')
    expect(await screen.findByLabelText('1 haijasomwa')).toBeInTheDocument()
    const link = await screen.findByRole('link', { name: /Bima ya Gari la kanisa/ })
    expect(link).toHaveAttribute('href', '/assets/7')
    // Only the unread one offers "Imesomwa".
    expect(screen.getAllByRole('button', { name: 'Imesomwa' })).toHaveLength(1)

    await user.click(screen.getByRole('button', { name: 'Imesomwa' }))
    await waitFor(() => expect(api.callsTo('POST /api/v1/notifications/7/read')).toHaveLength(1))
    await user.click(screen.getByRole('button', { name: 'Zote zimesomwa' }))
    await waitFor(() => expect(api.callsTo('POST /api/v1/notifications/read-all')).toHaveLength(1))
  })

  it('says when there is nothing, and shows no count', async () => {
    mockApi({ ...session, 'GET /api/v1/notifications': () => json(200, { items: [], unread: 0 }) })
    renderApp('/notifications')
    expect(await screen.findByText('Bado hakuna arifa.')).toBeInTheDocument()
    expect(screen.queryByLabelText(/haijasomwa|hazijasomwa/)).not.toBeInTheDocument()
  })
})
