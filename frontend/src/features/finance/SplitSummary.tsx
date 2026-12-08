import { useTranslation } from 'react-i18next'

import { percent } from './api'

interface Share {
  fund_code: string
  fund_name_sw: string
  fund_name_en: string
  percentage: string
  receives_remainder: boolean
}

/** "58% Sadaka 58% (Konferensi) · 42% Sadaka 42% · salio" on one line. */
export function SplitSummary({ rules }: { rules: Share[] }) {
  const { t, i18n } = useTranslation()
  if (rules.length === 0) {
    return <span className="text-amber-800">{t('finance.categories.noSplit')}</span>
  }
  const english = i18n.resolvedLanguage === 'en'
  return (
    <ul className="flex flex-wrap gap-x-3 gap-y-1">
      {rules.map((r) => (
        <li key={r.fund_code} title={r.fund_code}>
          <span className="font-medium">{percent(r.percentage)}</span>{' '}
          {english ? r.fund_name_en : r.fund_name_sw}
          {r.receives_remainder && (
            <span className="text-xs text-slate-500"> ({t('finance.remainder')})</span>
          )}
        </li>
      ))}
    </ul>
  )
}
