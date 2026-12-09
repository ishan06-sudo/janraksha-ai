import { defineConfig, devices } from '@playwright/test'

const baseURL = process.env.JANRAKSHA_TEST_URL ?? 'http://127.0.0.1:8000'
const executablePath = process.env.JANRAKSHA_CHROME
export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  use: { baseURL, launchOptions: executablePath ? {executablePath} : {} },
  projects: [{name: 'chromium', use: {...devices['Desktop Chrome']}}],
})
