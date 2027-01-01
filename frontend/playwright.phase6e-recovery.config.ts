import { defineConfig, devices } from "@playwright/test";

const frontendPort = process.env.HOMEPILOT_PHASE6_FRONTEND_PORT ?? "5173";
const frontendUrl = `http://127.0.0.1:${frontendPort}`;

export default defineConfig({
  testDir: "./e2e",
  testMatch: "phase6e-recovery.spec.ts",
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: frontendUrl, trace: "retain-on-failure", screenshot: "only-on-failure", reducedMotion: "no-preference" },
  projects: [{ name: "chromium-isolated", use: { ...devices["Desktop Chrome"] } }],
  webServer: { command: `npm run dev -- --host 127.0.0.1 --port ${frontendPort}`, url: frontendUrl, reuseExistingServer: !process.env.CI, timeout: 30_000 },
  outputDir: "test-results-phase6e-recovery",
});
