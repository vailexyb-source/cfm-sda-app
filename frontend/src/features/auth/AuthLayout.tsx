import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { useAuth } from '../../auth/context'
import { LanguageSwitch } from '../../components/layout/LanguageSwitch'
import { Button } from '../../components/ui/Button'

/** Centred card for sign-in, password and two-step screens. */
export function AuthLayout({ title, children }: { title: string; children: ReactNode }) {
  const { t } = useTranslation()
  const { state, signOut } = useAuth()
  return (
    <div className="flex min-h-screen flex-col items-center bg-slate-50 px-4 py-10 text-slate-900">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-start justify-between">
          <div>
            <p className="text-brand-900 text-2xl font-semibold">{t('app.name')}</p>
            <p className="text-sm text-slate-600">{t('app.church')}</p>
          </div>
          <LanguageSwitch />
        </div>
        <main className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <h1 className="mb-4 text-xl font-semibold">{title}</h1>
          {children}
        </main>
        {state.status === 'signedIn' && (
          <p className="mt-4 text-center text-sm">
            <Button variant="link" onClick={() => void signOut()}>
              {t('auth.signOut')}
            </Button>
          </p>
        )}
      </div>
    </div>
  )
}
