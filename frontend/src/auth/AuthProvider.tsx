import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'

import { api, unwrap } from '../api/client'
import i18n, { LANGUAGE_KEY } from '../i18n'
import { clearDrafts, pruneDrafts } from '../lib/drafts'
import { AuthContext, type Auth, type AuthState, type SignedOutReason } from './context'
import { getSession, refreshSession, setSession, subscribe } from './session'

/** Signed out after this long without a click or key press (Security §3). */
export const IDLE_LIMIT_MS = 30 * 60_000
const IDLE_CHECK_MS = 15_000
const ACTIVITY_EVENTS = ['pointerdown', 'keydown', 'wheel', 'touchstart'] as const

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [state, setState] = useState<AuthState>({ status: 'loading' })
  const userId = useRef<number | null>(null)

  const load = useCallback(async () => {
    const session = getSession()
    if (!session) {
      setState({ status: 'signedOut' })
      return
    }
    const me = await unwrap(api.GET('/api/v1/me'))
    // The user's saved language applies unless they picked one on this device.
    if (!localStorage.getItem(LANGUAGE_KEY)) void i18n.changeLanguage(me.preferred_language)
    userId.current = me.id
    pruneDrafts()
    setState({ status: 'signedIn', purpose: session.purpose, me })
  }, [])

  const signOut = useCallback(
    async (reason?: SignedOutReason) => {
      try {
        await api.POST('/api/v1/auth/logout')
      } catch {
        // Offline: the refresh cookie expires on its own; forget the session locally anyway.
      }
      // Unsaved rows kept on this device survive an idle or expired session (to be restored
      // at the next sign-in) but not a deliberate sign-out.
      if (reason === undefined && userId.current !== null) clearDrafts(userId.current)
      userId.current = null
      setSession(null)
      queryClient.clear()
      setState({ status: 'signedOut', reason })
    },
    [queryClient],
  )

  const signIn = useCallback<Auth['signIn']>(
    async (tokens) => {
      setSession(tokens)
      await load()
    },
    [load],
  )

  // Resume the session from the refresh cookie when the page loads.
  useEffect(() => {
    refreshSession()
      .then(() => load())
      .catch(() => setState({ status: 'signedOut' }))
  }, [load])

  // Follow the session store: a failed refresh ends the session; a refresh keeps purpose.
  useEffect(
    () =>
      subscribe(() => {
        const session = getSession()
        setState((prev) => {
          if (prev.status !== 'signedIn') return prev
          if (!session) return { status: 'signedOut', reason: 'expired' }
          return prev.purpose === session.purpose ? prev : { ...prev, purpose: session.purpose }
        })
      }),
    [],
  )

  // Idle timeout.
  const lastActivity = useRef(0) // set when the session starts
  const signedIn = state.status === 'signedIn'
  useEffect(() => {
    if (!signedIn) return
    lastActivity.current = Date.now()
    const touch = () => {
      lastActivity.current = Date.now()
    }
    for (const event of ACTIVITY_EVENTS) window.addEventListener(event, touch, { passive: true })
    const check = setInterval(() => {
      if (Date.now() - lastActivity.current >= IDLE_LIMIT_MS) void signOut('idle')
    }, IDLE_CHECK_MS)
    return () => {
      for (const event of ACTIVITY_EVENTS) window.removeEventListener(event, touch)
      clearInterval(check)
    }
  }, [signedIn, signOut])

  const auth = useMemo<Auth>(
    () => ({ state, signIn, signOut, reload: load }),
    [state, signIn, signOut, load],
  )
  return <AuthContext value={auth}>{children}</AuthContext>
}
