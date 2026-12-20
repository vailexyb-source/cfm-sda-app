// Test helpers: a fake API behind fetch, and the whole app rendered at a path.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'

import type { Schemas } from '../api/client'
import { AuthProvider } from '../auth/AuthProvider'
import type { TokenPurpose } from '../auth/session'
import { routes } from '../router'

type Handler = (request: Request) => Response | Promise<Response>

export function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
  })
}

export function problem(status: number, code: string): Response {
  return json(status, { type: 'about:blank', title: code, status, code })
}

export function tokens(purpose: TokenPurpose, token = `token-${purpose}`) {
  return { access_token: token, token_type: 'bearer', expires_in: 900, purpose }
}

export function makeMe(overrides: Partial<Schemas['MeOut']> = {}): Schemas['MeOut'] {
  return {
    id: 1,
    username: 'mweka',
    full_name: 'Mweka Hazina',
    email: null,
    phone: null,
    member_id: null,
    preferred_language: 'sw',
    is_active: true,
    must_change_password: false,
    mfa_enabled: true,
    locked_until: null,
    last_login_at: null,
    created_at: '2026-12-01T00:00:00Z',
    roles: [{ role_code: 'TREASURER', department_id: null }],
    permissions: {},
    requires_mfa: true,
    ...overrides,
  }
}

/**
 * Routes are "METHOD /path". A list of handlers is used in order; the last one repeats.
 * Every request is recorded (cloned, so tests can read bodies and headers).
 */
export function mockApi(routes: Record<string, Handler | Handler[]>) {
  const calls: Request[] = []
  const queues = new Map(
    Object.entries(routes).map(([key, value]) => [
      key,
      Array.isArray(value) ? [...value] : [value],
    ]),
  )
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const request =
      input instanceof Request ? input : new Request(new URL(String(input), location.origin), init)
    calls.push(request.clone())
    const key = `${request.method} ${new URL(request.url).pathname}`
    const queue = queues.get(key)
    if (!queue) return problem(404, `UNMOCKED ${key}`)
    const handler = queue.length > 1 ? queue.shift()! : queue[0]
    return handler(request)
  })
  vi.stubGlobal('fetch', fetchMock)
  return {
    calls,
    /** Requests made to "METHOD /path", in order. */
    callsTo: (key: string) => calls.filter((r) => `${r.method} ${new URL(r.url).pathname}` === key),
  }
}

export function renderApp(path = '/') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>,
  )
  return { router }
}

/**
 * The main menu with every group opened, so a test sees each link the user may use
 * (and can be sure a link it expects to be missing is not just inside a closed group).
 */
export async function findMainMenu(): Promise<HTMLElement> {
  const nav = await screen.findByRole('navigation', { name: 'Menyu kuu' })
  for (const group of within(nav).queryAllByRole('button', { expanded: false })) {
    fireEvent.click(group)
  }
  return nav
}
