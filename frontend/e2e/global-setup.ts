import { execFileSync } from 'node:child_process'

import { BACKEND_DIR, PYTHON, backendEnv } from '../playwright.config.ts'
import { USERS_FILE } from './support.ts'

/** Recreates the e2e database, migrates it and writes the test users to e2e/.state. */
export default function globalSetup() {
  execFileSync(PYTHON, ['-m', 'tests.e2e.reset', '--out', USERS_FILE], {
    cwd: BACKEND_DIR,
    env: { ...process.env, ...backendEnv },
    stdio: 'inherit',
  })
}
