import { useTranslation } from 'react-i18next'

/** "Desemba 2026" / "December 2026" in the screen's language. */
export function useMonthName() {
  const { i18n } = useTranslation()
  const locale = i18n.resolvedLanguage === 'en' ? 'en-GB' : 'sw-TZ'
  return (year: number, month: number) =>
    new Intl.DateTimeFormat(locale, { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(
      new Date(Date.UTC(year, month - 1, 1)),
    )
}
