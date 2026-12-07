import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import en from './en.json'
import sw from './sw.json'

export const LANGUAGES = ['sw', 'en'] as const
/** localStorage key for the language picked on this device. Not sensitive. */
export const LANGUAGE_KEY = 'cfm.language'

function savedLanguage(): string | null {
  try {
    return localStorage.getItem(LANGUAGE_KEY)
  } catch {
    return null
  }
}

void i18n.use(initReactI18next).init({
  resources: { sw: { translation: sw }, en: { translation: en } },
  lng: savedLanguage() ?? 'sw', // Kiswahili is the default (System Design §6)
  fallbackLng: 'sw',
  supportedLngs: LANGUAGES,
  interpolation: { escapeValue: false }, // React already escapes output
})

i18n.on('languageChanged', (lng) => document.documentElement.setAttribute('lang', lng))

export default i18n
