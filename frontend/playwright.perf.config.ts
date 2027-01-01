import { defineConfig, devices } from "@playwright/test";

/** Read-only UI performance run against a PRODUCTION build served by `vite preview` (see perf/ui-perf.spec.ts). No webServer here on purpose. */
export default defineConfig({
  testDir: "./perf",
  timeout: 240_000,
  reporter: [["list"]],
  outputDir: "test-results/perf",
  use: { baseURL: process.env.PERF_BASE_URL || "http://127.0.0.1:41900", ...devices["Desktop Chrome"] },
  projects: [{ name: "chromium" }],
});
