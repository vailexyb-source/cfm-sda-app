import { useTranslation } from 'react-i18next'

/** "Kiongozi — Kwaya", or the office alone for a church office. */
export function usePositionName() {
  const { i18n } = useTranslation()
  const english = i18n.resolvedLanguage === 'en'
  return (p: {
    title_sw: string
    title_en: string
    department_name_sw: string | null
    department_name_en: string | null
  }) => {
    const title = english ? p.title_en : p.title_sw
    const department = english ? p.department_name_en : p.department_name_sw
    return department ? `${title} — ${department}` : title
  }
}
