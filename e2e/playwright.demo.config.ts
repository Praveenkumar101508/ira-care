import { defineConfig } from '@playwright/test';

/**
 * The presenter guide (J.c, docs/demo/DEMO_SCRIPT.md) followed in a browser against the demo stack
 * (scripts/demo/up.sh and apps.sh): IRA_CARE_API=http://127.0.0.1:8000 DASHBOARD_URL=http://localhost:3000
 * FAMILY_URL=http://localhost:8081 npx playwright test -c playwright.demo.config.ts
 */
export default defineConfig({
  testDir: '.',
  testMatch: '*.demo.ts',
  timeout: 300_000,
  expect: { timeout: 30_000 },
  workers: 1,
  retries: 0,
  reporter: [['list'], ['json', { outputFile: 'presenter-guide-results.json' }]],
  use: { trace: 'off', video: 'off', viewport: { width: 1280, height: 800 }, actionTimeout: 20_000 },
});
