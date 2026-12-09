import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end tests: the real screens in a browser, against the real API and a throwaway
 * MariaDB database (cfm_e2e), recreated by e2e/global-setup.ts on every run.
 *
 *   npm run e2e            (needs MariaDB running and the backend's .venv or uv)
 *
 * Locally the installed Microsoft Edge is used (no browser download); set E2E_CHANNEL=chromium
 * to use Playwright's own Chromium (CI does, after `npx playwright install chromium`).
 */
const backend = fileURLToPath(new URL('../backend', import.meta.url))
const API_PORT = Number(process.env.E2E_API_PORT ?? 8001)
const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 5174)

function python(): string {
  if (process.env.E2E_PYTHON) return process.env.E2E_PYTHON
  const windows = `${backend}/.venv/Scripts/python.exe`
  return existsSync(windows) ? windows : `${backend}/.venv/bin/python`
}

/** Settings for every backend process: the e2e database, never the development one. */
export const backendEnv: Record<string, string> = {
  APP_ENV: 'test',
  DB_NAME: process.env.E2E_DB_NAME ?? 'cfm_e2e',
  APP_BASE_URL: `http://localhost:${WEB_PORT}`,
}
export const PYTHON = python()
export const BACKEND_DIR = backend

const channel = process.env.E2E_CHANNEL ?? (process.platform === 'win32' ? 'msedge' : 'chromium')

export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/global-setup.ts',
  // The journeys build on each other's data (one database), so files run one at a time,
  // in the order of their number prefix (01-auth, 02-sabbath, ...).
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    locale: 'en-GB',
    timezoneId: 'Africa/Dar_es_Salaam',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: channel,
      use: {
        ...devices['Desktop Chrome'],
        ...(channel === 'chromium' ? {} : { channel }),
      },
    },
  ],
  webServer: [
    {
      command: `"${PYTHON}" -m uvicorn app.main:app --host 127.0.0.1 --port ${API_PORT}`,
      cwd: backend,
      env: backendEnv,
      url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      // --bypass-lock: runs next to a developer's own `npm run dev` (Vite allows one per project).
      command: `npx vite --port ${WEB_PORT} --strictPort --bypass-lock`,
      env: { VITE_API_PROXY: `http://127.0.0.1:${API_PORT}` },
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
