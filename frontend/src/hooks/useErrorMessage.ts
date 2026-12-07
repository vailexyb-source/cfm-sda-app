import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiProblem } from '../api/client'

/** Turns an API error into a sentence in the user's language, by its stable `code`. */
export function useErrorMessage(): (error: unknown) => string {
  const { t, i18n } = useTranslation()
  return useCallback(
    (error: unknown) => {
      const code = error instanceof ApiProblem ? error.code : 'UNKNOWN'
      const key = `errors.${code}`
      return i18n.exists(key) ? t(key) : t('errors.UNKNOWN')
    },
    [t, i18n],
  )
}
