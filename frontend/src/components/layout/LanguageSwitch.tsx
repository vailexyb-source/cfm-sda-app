import { useTranslation } from 'react-i18next'

import { api } from '../../api/client'
import { useAuth } from '../../auth/context'
import { LANGUAGE_KEY, LANGUAGES } from '../../i18n'

/**
 * Kiswahili / English (System Design §4.4). The choice is kept on this device and, when
 * signed in with a full session, saved to the user's profile so other devices follow it.
 */
export function LanguageSwitch({ className = '' }: { className?: string }) {
  const { t, i18n } = useTranslation()
  const { state } = useAuth()
  const fullSession = state.status === 'signedIn' && state.purpose === 'access'

  const choose = (lng: (typeof LANGUAGES)[number]) => {
    localStorage.setItem(LANGUAGE_KEY, lng)
    void i18n.changeLanguage(lng)
    if (fullSession) {
      // Best effort: the screen has already switched; a failed save only affects other devices.
      void api.PATCH('/api/v1/me', { body: { preferred_language: lng } }).catch(() => undefined)
    }
  }

  return (
    <div role="group" aria-label={t('common.language')} className={`flex gap-1 ${className}`}>
      {LANGUAGES.map((lng) => {
        const active = i18n.resolvedLanguage === lng
        return (
          <button
            key={lng}
            type="button"
            lang={lng}
            aria-pressed={active}
            onClick={() => choose(lng)}
            className={`rounded px-2 py-1 text-xs font-medium uppercase ${
              active ? 'bg-brand-700 text-white' : 'text-slate-600 hover:bg-slate-200'
            }`}
          >
            {lng}
          </button>
        )
      })}
    </div>
  )
}
