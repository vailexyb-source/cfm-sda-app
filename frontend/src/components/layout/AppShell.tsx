import { useTranslation } from 'react-i18next'
import { NavLink, Outlet } from 'react-router'

export function AppShell() {
  const { t } = useTranslation()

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
      <main className="flex-1 p-6">
        <Outlet />
      </main>
    </div>
  )
}
