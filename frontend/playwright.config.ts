import { defineConfig } from '@playwright/test'

// Uses the real API, worker and database, so `make up` has to run first.
export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  expect: { timeout: 15_000 }, // each pretend step takes 3 seconds
  forbidOnly: Boolean(process.env.CI),
  use: { baseURL: 'http://localhost:5173', trace: 'retain-on-failure' },
  webServer: { command: 'npm run dev', url: 'http://localhost:5173', reuseExistingServer: true },
})
