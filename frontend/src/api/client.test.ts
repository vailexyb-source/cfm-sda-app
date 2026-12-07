import { describe, expect, it } from 'vitest'

import { getSession, setSession } from '../auth/session'
import { json, makeMe, mockApi, problem, tokens } from '../test/api'
import { ApiProblem, api, unwrap } from './client'

describe('authFetch', () => {
  it('refreshes an expired access token once and repeats the request', async () => {
    setSession(tokens('access', 'old'))
    const calls = mockApi({
      'GET /api/v1/me': [() => problem(401, 'TOKEN_INVALID'), () => json(200, makeMe())],
      'POST /api/v1/auth/refresh': () => json(200, tokens('access', 'new')),
    })
    const me = await unwrap(api.GET('/api/v1/me'))
    expect(me.username).toBe('mweka')
    const auth = calls.callsTo('GET /api/v1/me').map((r) => r.headers.get('Authorization'))
    expect(auth).toEqual(['Bearer old', 'Bearer new'])
    expect(getSession()?.accessToken).toBe('new')
  })

  it('ends the session when the refresh cookie is no longer valid', async () => {
    setSession(tokens('access', 'old'))
    mockApi({
      'GET /api/v1/me': () => problem(401, 'TOKEN_INVALID'),
      'POST /api/v1/auth/refresh': () => problem(401, 'REFRESH_INVALID'),
    })
    await expect(unwrap(api.GET('/api/v1/me'))).rejects.toMatchObject({ code: 'TOKEN_INVALID' })
    expect(getSession()).toBeNull()
  })

  it('keeps the session when the server is restarting', async () => {
    setSession(tokens('access', 'old'))
    mockApi({
      'GET /api/v1/me': () => problem(401, 'TOKEN_INVALID'),
      'POST /api/v1/auth/refresh': () => new Response('Bad Gateway', { status: 502 }),
    })
    await expect(unwrap(api.GET('/api/v1/me'))).rejects.toBeInstanceOf(ApiProblem)
    expect(getSession()?.accessToken).toBe('old')
  })

  it('shares one refresh between concurrent requests (the cookie rotates)', async () => {
    setSession(tokens('access', 'old'))
    const calls = mockApi({
      'GET /api/v1/me': [
        () => problem(401, 'TOKEN_INVALID'),
        () => problem(401, 'TOKEN_INVALID'),
        () => json(200, makeMe()),
      ],
      'POST /api/v1/auth/refresh': () => json(200, tokens('access', 'new')),
    })
    await Promise.all([unwrap(api.GET('/api/v1/me')), unwrap(api.GET('/api/v1/me'))])
    expect(calls.callsTo('POST /api/v1/auth/refresh')).toHaveLength(1)
  })

  it('reports a network failure as NETWORK_ERROR', async () => {
    mockApi({ 'GET /api/v1/health': () => Promise.reject(new TypeError('Failed to fetch')) })
    await expect(unwrap(api.GET('/api/v1/health'))).rejects.toMatchObject({
      code: 'NETWORK_ERROR',
    })
  })
})
