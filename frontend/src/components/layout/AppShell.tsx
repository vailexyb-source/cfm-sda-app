import { Menu } from 'lucide-react'
import { Suspense, useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Outlet, useLocation } from 'react-router'

import { useAuth } from '../../auth/context'
import { NotificationsLink } from '../../features/notifications/NotificationsLink'
import { Alert } from '../ui/Alert'
import { Button } from '../ui/Button'
import { LanguageSwitch } from './LanguageSwitch'
import { COLLAPSED_KEY, Sidebar } from './Sidebar'
import { UserMenu } from './UserMenu'

/** One-off messages passed in navigation state, e.g. after a password change. */
type Notice = 'passwordChanged'

export function AppShell() {
  const { t } = useTranslation()
  const { state, signOut } = useAuth()
  const location = useLocation()
  const notice = (location.state as { notice?: Notice } | null)?.notice
  const me = state.status === 'signedIn' ? state.me : null

  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSED_KEY) === '1')
  const [mobileOpen, setMobileOpen] = useState(false)
  const closeMobile = useCallback(() => setMobileOpen(false), [])
  const toggleCollapsed = () =>
    setCollapsed((value) => {
      localStorage.setItem(COLLAPSED_KEY, value ? '0' : '1')
      return !value
    })

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        collapsed={collapsed}
        onToggleCollapsed={toggleCollapsed}
        mobileOpen={mobileOpen}
        onCloseMobile={closeMobile}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-2 border-b border-slate-200 bg-white/90 px-4 backdrop-blur md:px-6">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label={t('nav.open')}
            aria-expanded={mobileOpen}
            aria-controls="app-sidebar"
            className="focus-visible:outline-brand-600 -ml-1 rounded-md p-2 text-slate-700 hover:bg-slate-100 focus-visible:outline-2 md:hidden"
          >
            <Menu className="size-5" aria-hidden="true" />
          </button>
          <p className="truncate text-sm font-semibold text-slate-900 md:hidden">{t('app.name')}</p>
          <div className="flex-1" />
          <LanguageSwitch />
          {me ? (
            <>
              <NotificationsLink />
              <UserMenu me={me} onSignOut={() => void signOut()} />
            </>
          ) : (
            <Button variant="secondary" onClick={() => void signOut()}>
              {t('auth.signOut')}
            </Button>
          )}
        </header>
        <main className="flex-1 p-4 md:p-6">
          {notice === 'passwordChanged' && (
            <div className="mb-4">
              <Alert tone="success">{t('auth.passwordChanged')}</Alert>
            </div>
          )}
          <Suspense fallback={<p className="text-sm text-slate-600">{t('common.loading')}</p>}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  )
}
