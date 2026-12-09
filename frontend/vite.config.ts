import { fileURLToPath } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { configDefaults } from 'vitest/config'

// The folder of this file, spelled as Node resolves it. Git Bash on Windows starts
// processes in "c:\..." while modules resolve to "C:\..."; a root taken from the
// working directory then loads vitest twice ("failed to find the current suite").
const root = fileURLToPath(new URL('.', import.meta.url)).replace(/^[a-z]:/, (d) => d.toUpperCase())

export default defineConfig({
  root,
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Same-origin API in development, as Nginx does in production (AD-6).
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY ?? 'http://localhost:8000',
        changeOrigin: false,
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    // e2e/ holds Playwright's browser tests (npm run e2e), not Vitest's.
    exclude: [...configDefaults.exclude, 'e2e/**'],
  },
})
