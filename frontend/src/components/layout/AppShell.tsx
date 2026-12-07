import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet, useLocation } from 'react-router'

import { useAuth } from '../../auth/context'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'
import { LanguageSwitch } from './LanguageSwitch'

/** One-off messages passed in navigation state, e.g. after a password change. */
type Notice = 'passwordChanged'

export function AppShell() {
  const { t } = useTranslation()
  const { state, signOut } = useAuth()
  const location = useLocation()
  const notice = (location.state as { notice?: Notice } | null)?.notice
  const me = state.status === 'signedIn' ? state.me : null

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="bg-brand-900 hidden w-60 shrink-0 text-white md:block">
        <div className="px-5 py-4">
          <p className="text-lg font-semibold">{t('app.name')}</p>
          <p className="text-brand-100 text-xs">{t('app.church')}</p>
        </div>
        <nav className="px-2">
          <NavLink
            to="/"
            end
            className={({ isActive }) =>
              `block rounded-md px-3 py-2 text-sm ${isActive ? 'bg-brand-700' : 'hover:bg-brand-700/60'}`
            }
          >
            {t('nav.dashboard')}
          </NavLink>
        </nav>
      </aside>
      <div className="flex flex-1 flex-col">
        <header className="flex items-center justify-end gap-4 border-b border-slate-200 bg-white px-6 py-2 text-sm">
          <LanguageSwitch />
          {me && (
            <>
              <span className="text-slate-700" title={me.username}>
                {me.full_name}
              </span>
              <Link to="/password" className="text-brand-700 hover:underline">
                {t('auth.changePassword')}
              </Link>
              {!me.mfa_enabled && (
                <Link to="/mfa-setup" className="text-brand-700 hover:underline">
                  {t('mfa.turnOn')}
                </Link>
              )}
            </>
          )}
          <Button variant="secondary" onClick={() => void signOut()}>
            {t('auth.signOut')}
          </Button>
        </header>
        <main className="flex-1 p-6">
          {notice === 'passwordChanged' && (
            <div className="mb-4">
              <Alert tone="success">{t('auth.passwordChanged')}</Alert>
            </div>
          )}
          <Outlet />
        </main>
      </div>
    </div>
  )
}
