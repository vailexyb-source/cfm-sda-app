import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

import { setSession } from '../auth/session'
import i18n from '../i18n'

afterEach(async () => {
  cleanup()
  setSession(null) // the session store is module state: never leak it between tests
  vi.unstubAllGlobals()
  vi.useRealTimers()
  vi.restoreAllMocks()
  localStorage.clear()
  await i18n.changeLanguage('sw')
})
