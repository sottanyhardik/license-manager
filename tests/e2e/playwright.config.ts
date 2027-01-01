import { defineConfig, devices } from "@playwright/test";

// Read-only browser suite against the already-running dev stack (Vite :5173 proxying API :8000).
// Run from tests/e2e:  LM_USERNAME=... LM_PASSWORD=... npx playwright test -c playwright.config.ts
export default defineConfig({
  testDir: ".",
  testMatch: /.*\.spec\.ts/,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  workers: 1, // login is throttled to 10/min; signIn() reuses one session per worker
  retries: 0,
  globalSetup: "./global-setup.ts",
  outputDir: "../../frontend/test-results/e2e-suite",
  reporter: [["line"], ["json", { outputFile: "../../frontend/test-results/e2e-suite/report.json" }]],
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL || "http://localhost:5173",
    trace: "retain-on-failure",
    video: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "tablet-768", use: { ...devices["Desktop Chrome"], viewport: { width: 768, height: 1024 } } },
    { name: "mobile-390", use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true } },
  ],
});
