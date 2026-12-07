// The signed-in session (Security §3, System Design §4.5):
// - the access token lives only in this module's memory, never in localStorage;
// - the refresh token is an httpOnly cookie the browser sends to /api/v1/auth only;
// - a new access token is fetched shortly before the current one expires.
import type { components } from '../api/schema'

type TokenResponse = components['schemas']['TokenResponse']
export type TokenPurpose = components['schemas']['TokenPurpose']

export interface Session {
  accessToken: string
  purpose: TokenPurpose
  expiresAt: number
}

const REFRESH_URL = '/api/v1/auth/refresh'
/** Refresh this long before the access token expires. */
const REFRESH_MARGIN_MS = 60_000

let current: Session | null = null
let timer: ReturnType<typeof setTimeout> | undefined
let inFlight: Promise<Session | null> | null = null
const listeners = new Set<() => void>()

export function getSession(): Session | null {
  return current
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function setSession(tokens: TokenResponse | null): void {
  clearTimeout(timer)
  current = tokens && {
    accessToken: tokens.access_token,
    purpose: tokens.purpose,
    expiresAt: Date.now() + tokens.expires_in * 1000,
  }
  if (tokens) {
    const delay = Math.max(tokens.expires_in * 1000 - REFRESH_MARGIN_MS, 5_000)
    timer = setTimeout(() => void refreshSession().catch(() => undefined), delay)
  }
  for (const listener of listeners) listener()
}

/**
 * Gets a new access token with the refresh cookie. Concurrent callers share one request,
 * because the server rotates the cookie and would treat a second use as token theft.
 * Resolves null when the session has ended (4xx); rejects on a network failure or a 5xx,
 * so a dropped connection or a server restart does not sign the user out.
 */
export function refreshSession(): Promise<Session | null> {
  inFlight ??= (async () => {
    try {
      const response = await fetch(REFRESH_URL, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
      })
      if (response.ok) {
        setSession((await response.json()) as TokenResponse)
      } else if (response.status >= 400 && response.status < 500) {
        setSession(null)
      } else {
        // 502/503 while the server restarts: keep the session and try again later.
        throw new Error(`refresh failed: HTTP ${response.status}`)
      }
      return current
    } finally {
      inFlight = null
    }
  })()
  return inFlight
}
