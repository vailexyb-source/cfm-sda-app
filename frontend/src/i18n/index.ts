import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import en from './en.json'
import sw from './sw.json'

void i18n.use(initReactI18next).init({
  resources: { sw: { translation: sw }, en: { translation: en } },
  lng: 'sw', // Kiswahili is the default (System Design §6)
  fallbackLng: 'sw',
  interpolation: { escapeValue: false }, // React already escapes output
})

export default i18n
