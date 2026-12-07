import { useTranslation } from 'react-i18next'
import { Navigate, Outlet, useLocation, type Location } from 'react-router'

import { requiredStep, useAuth } from './context'

export type AuthStep = '/password' | '/mfa-setup'

export function LoadingScreen() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
      <span role="status">{t('common.loading')}</span>
    </div>
  )
}

function ToLogin() {
  const location = useLocation()
  return <Navigate to="/login" replace state={{ from: location }} />
}

/** The app itself: a full session only. Limited tokens are sent to their one screen. */
export function RequireFullSession() {
  const { state } = useAuth()
  if (state.status === 'loading') return <LoadingScreen />
  if (state.status === 'signedOut') return <ToLogin />
  const step = requiredStep(state.purpose)
  return step ? <Navigate to={step} replace /> : <Outlet />
}

/**
 * The password and two-step screens. Reachable with the limited token they are for, and
 * with a full session (voluntary password change; turning on two-step verification).
 */
export function RequireStep({ step }: { step: AuthStep }) {
  const { state } = useAuth()
  if (state.status === 'loading') return <LoadingScreen />
  if (state.status === 'signedOut') return <ToLogin />
  const required = requiredStep(state.purpose)
  if (required && required !== step) return <Navigate to={required} replace />
  if (step === '/mfa-setup' && !required && state.me.mfa_enabled) {
    return <Navigate to="/" replace />
  }
  return <Outlet />
}

/** The sign-in screen: once signed in, go where the user was headed. */
export function RedirectIfSignedIn() {
  const { state } = useAuth()
  const location = useLocation()
  if (state.status === 'loading') return <LoadingScreen />
  if (state.status === 'signedIn') {
    const from = (location.state as { from?: Location } | null)?.from
    const target = requiredStep(state.purpose) ?? (from ? from.pathname + from.search : '/')
    return <Navigate to={target} replace />
  }
  return <Outlet />
}
