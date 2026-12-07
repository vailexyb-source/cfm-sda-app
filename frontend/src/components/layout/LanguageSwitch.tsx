import { useTranslation } from 'react-i18next'

import { LANGUAGE_KEY, LANGUAGES } from '../../i18n'

/** Kiswahili / English. The choice is kept on this device (System Design §4.4). */
export function LanguageSwitch({ className = '' }: { className?: string }) {
  const { t, i18n } = useTranslation()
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
            onClick={() => {
              localStorage.setItem(LANGUAGE_KEY, lng)
              void i18n.changeLanguage(lng)
            }}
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
