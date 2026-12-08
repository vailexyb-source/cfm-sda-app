import { createContext, useContext } from 'react'

import type { Schemas } from '../api/client'
import type { TokenPurpose } from './session'

export type Me = Schemas['MeOut']
export type TokenResponse = Schemas['TokenResponse']

/** Why the user is on the sign-in screen, when it was not their choice. */
export type SignedOutReason = 'idle' | 'expired'

export type AuthState =
  | { status: 'loading' }
  | { status: 'signedOut'; reason?: SignedOutReason }
  | { status: 'signedIn'; purpose: TokenPurpose; me: Me }

export interface Auth {
  state: AuthState
  /** Stores tokens from login, password change or MFA enrolment and reloads the user. */
  signIn: (tokens: TokenResponse) => Promise<void>
  signOut: (reason?: SignedOutReason) => Promise<void>
  /** Reloads /me, e.g. after the user's own details changed. */
  reload: () => Promise<void>
}

export const AuthContext = createContext<Auth | null>(null)

export function useAuth(): Auth {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useAuth must be used inside <AuthProvider>')
  return auth
}

/** The screen a limited token is restricted to, or null for a full session. */
export function requiredStep(purpose: TokenPurpose): string | null {
  if (purpose === 'password_change') return '/password'
  if (purpose === 'mfa_setup') return '/mfa-setup'
  return null
}

/** Permission check for showing or hiding UI. The server enforces permissions anyway. */
export function hasPermission(me: Me, code: string): boolean {
  return code in me.permissions
}

/**
 * May the signed-in user use this permission (or, given a list, any of them)? With
 * `wholeChurch`, a grant limited to some departments does not count (members, until
 * department membership exists: gap G20). Only for showing or hiding UI: the server
 * checks every request.
 */
export function can(
  me: Me,
  code: string | readonly string[],
  { wholeChurch = false } = {},
): boolean {
  const codes = typeof code === 'string' ? [code] : code
  return codes.some((c) => hasPermission(me, c) && (!wholeChurch || me.permissions[c] === null))
}

export function useCan(
  code: string | readonly string[],
  options?: { wholeChurch?: boolean },
): boolean {
  const { state } = useAuth()
  return state.status === 'signedIn' && can(state.me, code, options)
}
