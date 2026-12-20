import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { json, makeMe, mockApi, problem, renderApp, tokens } from '../../test/api'

const health = () => json(200, { status: 'ok' })
const signedOut = () => problem(401, 'REFRESH_INVALID')

describe('sign-in', () => {
  it('sends a visitor without a session to the sign-in screen', async () => {
    mockApi({ 'POST /api/v1/auth/refresh': signedOut })
    const { router } = renderApp('/')
    expect(await screen.findByRole('heading', { name: 'Ingia' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
  })

  it('resumes a session from the refresh cookie', async () => {
    const api = mockApi({
      'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
      'GET /api/v1/me': () => json(200, makeMe()),
      'GET /api/v1/health': health,
    })
    renderApp('/')
    expect(await screen.findByRole('heading', { name: 'Dashibodi' })).toBeInTheDocument()
    expect(screen.getByText('Mweka Hazina')).toBeInTheDocument()
    const refresh = api.callsTo('POST /api/v1/auth/refresh')[0]
    expect(refresh.headers.get('X-Requested-With')).toBe('XMLHttpRequest')
    expect(api.callsTo('GET /api/v1/me')[0].headers.get('Authorization')).toBe(
      'Bearer token-access',
    )
  })

  it('asks for the authenticator code after a correct password', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      'POST /api/v1/auth/refresh': signedOut,
      'POST /api/v1/auth/login': [
        () => problem(401, 'MFA_REQUIRED'),
        () => json(200, tokens('access')),
      ],
      'GET /api/v1/me': () => json(200, makeMe()),
      'GET /api/v1/health': health,
    })
    renderApp('/')
    await user.type(await screen.findByLabelText('Jina la mtumiaji'), ' mweka ')
    await user.type(screen.getByLabelText('Nenosiri'), 'safe passphrase here')
    await user.click(screen.getByRole('button', { name: 'Ingia' }))

    await user.type(await screen.findByLabelText('Namba ya uthibitisho'), '123456')
    await user.click(screen.getByRole('button', { name: 'Thibitisha' }))

    expect(await screen.findByRole('heading', { name: 'Dashibodi' })).toBeInTheDocument()
    const [first, second] = api.callsTo('POST /api/v1/auth/login')
    expect(await first.json()).toEqual({
      username: 'mweka',
      password: 'safe passphrase here',
      otp: null,
    })
    expect(await second.json()).toMatchObject({ username: 'mweka', otp: '123456' })
  })

  it('shows a wrong password without saying which part was wrong', async () => {
    const user = userEvent.setup()
    mockApi({
      'POST /api/v1/auth/refresh': signedOut,
      'POST /api/v1/auth/login': () => problem(401, 'INVALID_CREDENTIALS'),
    })
    renderApp('/login')
    await user.type(await screen.findByLabelText('Jina la mtumiaji'), 'mweka')
    await user.type(screen.getByLabelText('Nenosiri'), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Ingia' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Jina la mtumiaji au nenosiri si sahihi',
    )
    expect(screen.getByLabelText('Nenosiri')).toHaveValue('')
  })

  it('explains a rate limit from Nginx, which is not a problem+json body', async () => {
    const user = userEvent.setup()
    mockApi({
      'POST /api/v1/auth/refresh': signedOut,
      'POST /api/v1/auth/login': () => new Response('<html>429</html>', { status: 429 }),
    })
    renderApp('/login')
    await user.type(await screen.findByLabelText('Jina la mtumiaji'), 'mweka')
    await user.type(screen.getByLabelText('Nenosiri'), 'whatever')
    await user.click(screen.getByRole('button', { name: 'Ingia' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Majaribio mengi mno')
  })
})

describe('first sign-in steps', () => {
  it('makes a temporary password be changed before anything else', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      'POST /api/v1/auth/refresh': () => json(200, tokens('password_change')),
      'GET /api/v1/me': [
        () => json(200, makeMe({ must_change_password: true })),
        () => json(200, makeMe()),
      ],
      'POST /api/v1/auth/password/change': [
        () => problem(422, 'PASSWORD_TOO_COMMON'),
        () => json(200, tokens('access')),
      ],
      'GET /api/v1/health': health,
    })
    const { router } = renderApp('/')
    expect(
      await screen.findByText('Weka nenosiri lako jipya kabla ya kuendelea.'),
    ).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/password')

    await user.type(screen.getByLabelText('Nenosiri la sasa'), 'Temp-Pass-123')
    await user.type(screen.getByLabelText('Nenosiri jipya'), 'short')
    await user.type(screen.getByLabelText('Rudia nenosiri jipya'), 'other')
    await user.click(screen.getByRole('button', { name: 'Badilisha nenosiri' }))
    expect(screen.getByText('Nenosiri jipya liwe na angalau herufi 10.')).toBeInTheDocument()
    expect(screen.getByText('Manenosiri mawili hayafanani')).toBeInTheDocument()
    expect(api.callsTo('POST /api/v1/auth/password/change')).toHaveLength(0)

    const next = screen.getByLabelText('Nenosiri jipya')
    const confirm = screen.getByLabelText('Rudia nenosiri jipya')
    await user.clear(next)
    await user.type(next, 'password123')
    await user.clear(confirm)
    await user.type(confirm, 'password123')
    await user.click(screen.getByRole('button', { name: 'Badilisha nenosiri' }))
    expect(await screen.findByText(/ni la kawaida mno/)).toBeInTheDocument()

    await user.clear(next)
    await user.type(next, 'mvua ya masika 2026')
    await user.clear(confirm)
    await user.type(confirm, 'mvua ya masika 2026')
    await user.click(screen.getByRole('button', { name: 'Badilisha nenosiri' }))
    expect(await screen.findByRole('heading', { name: 'Dashibodi' })).toBeInTheDocument()
    expect(await api.callsTo('POST /api/v1/auth/password/change')[1].json()).toEqual({
      current_password: 'Temp-Pass-123',
      new_password: 'mvua ya masika 2026',
    })
  })

  it('enrols two-step verification and shows the recovery codes once', async () => {
    const user = userEvent.setup()
    const codes = Array.from({ length: 10 }, (_, i) => `ABCD-EF${i}${i}`)
    const api = mockApi({
      'POST /api/v1/auth/refresh': () => json(200, tokens('mfa_setup')),
      'GET /api/v1/me': [
        () => json(200, makeMe({ mfa_enabled: false })),
        () => json(200, makeMe({ mfa_enabled: true })),
      ],
      'POST /api/v1/auth/mfa/setup': () =>
        json(200, {
          secret: 'JBSWY3DPEHPK3PXP',
          otpauth_uri: 'otpauth://totp/CFM:mweka?secret=JBSWY3DPEHPK3PXP&issuer=CFM',
        }),
      'POST /api/v1/auth/mfa/verify': () =>
        json(200, { ...tokens('access', 'token-after-mfa'), recovery_codes: codes }),
      'GET /api/v1/health': health,
    })
    renderApp('/')
    expect(await screen.findByText('JBSW Y3DP EHPK 3PXP')).toBeInTheDocument()
    const qr = screen.getByAltText('Msimbo wa QR kwa programu yako ya uthibitisho')
    expect(qr.getAttribute('src')).toMatch(/^data:image\/svg\+xml/)

    await user.type(screen.getByLabelText('Namba kutoka kwenye programu'), '123 456')
    await user.click(screen.getByRole('button', { name: 'Thibitisha' }))

    expect(await screen.findByText('ABCD-EF00')).toBeInTheDocument()
    expect(
      screen.getAllByRole('listitem').filter((li) => li.textContent?.startsWith('ABCD')),
    ).toHaveLength(10)
    const proceed = screen.getByRole('button', { name: 'Endelea' })
    expect(proceed).toBeDisabled()
    await user.click(screen.getByLabelText(/Nimehifadhi namba zangu/))
    await user.click(proceed)

    expect(await screen.findByRole('heading', { name: 'Dashibodi' })).toBeInTheDocument()
    expect(api.callsTo('POST /api/v1/auth/mfa/setup')).toHaveLength(1)
    expect(await api.callsTo('POST /api/v1/auth/mfa/verify')[0].json()).toEqual({ otp: '123456' })
    expect(api.callsTo('GET /api/v1/me').at(-1)?.headers.get('Authorization')).toBe(
      'Bearer token-after-mfa',
    )
  })
})

describe('session end', () => {
  it('signs out after 30 minutes without activity', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const api = mockApi({
      'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
      'GET /api/v1/me': () => json(200, makeMe()),
      'GET /api/v1/health': health,
      'POST /api/v1/auth/logout': () => new Response(null, { status: 204 }),
    })
    renderApp('/')
    expect(await screen.findByRole('heading', { name: 'Dashibodi' })).toBeInTheDocument()

    const start = Date.now()
    vi.spyOn(Date, 'now').mockReturnValue(start + 31 * 60_000)
    vi.advanceTimersByTime(15_000)

    expect(await screen.findByText(/dakika 30 bila kutumia mfumo/)).toBeInTheDocument()
    await waitFor(() => expect(api.callsTo('POST /api/v1/auth/logout')).toHaveLength(1))
  })

  it('signs out from the top bar', async () => {
    const user = userEvent.setup()
    const api = mockApi({
      'POST /api/v1/auth/refresh': () => json(200, tokens('access')),
      'GET /api/v1/me': () => json(200, makeMe()),
      'GET /api/v1/health': health,
      'POST /api/v1/auth/logout': () => new Response(null, { status: 204 }),
    })
    renderApp('/')
    await user.click(await screen.findByRole('button', { name: /^Akaunti yangu/ }))
    await user.click(screen.getByRole('button', { name: 'Toka' }))
    expect(await screen.findByRole('heading', { name: 'Ingia' })).toBeInTheDocument()
    expect(api.callsTo('POST /api/v1/auth/logout')).toHaveLength(1)
  })
})
