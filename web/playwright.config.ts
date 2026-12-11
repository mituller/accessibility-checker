// End-to-end tests for the scanner page (feature 004 contracts/ui-states.md, E-01 to E-06).
//
// Without BASE_URL, Playwright builds the page and starts the Python server serving it, as in production
// (A11Y_WEB_DIR=web/dist), and runs every spec except the live check in four browsers.
// With BASE_URL (the deploy check, research R10), it runs only e2e/live-check.spec.ts against that address.
import { defineConfig, devices } from "@playwright/test";

const liveUrl = process.env.BASE_URL;
const localUrl = "http://127.0.0.1:8000";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  ...(liveUrl ? { testMatch: "live-check.spec.ts" } : { testIgnore: "live-check.spec.ts" }),
  use: {
    baseURL: liveUrl ?? localUrl,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "firefox", use: { ...devices["Desktop Firefox"] } },
    { name: "webkit", use: { ...devices["Desktop Safari"] } },
    { name: "edge", use: { ...devices["Desktop Edge"], channel: "msedge" } },
  ],
  ...(liveUrl
    ? {}
    : {
        webServer: [
          {
            // --allow-loopback-scans: development only, so the real-scan and parity specs can scan the fixture
            // pages below (the server refuses the flag on Lambda).
            command:
              "npm run build && cd .. && A11Y_WEB_DIR=web/dist uv run a11y-audit --transport http --port 8000 " +
              "--allow-loopback-scans",
            url: `${localUrl}/`,
            reuseExistingServer: !process.env.CI,
            timeout: 180_000,
            env: { VIRTUAL_ENV: "" },
          },
          {
            command: "python3 -m http.server 8001 --bind 127.0.0.1 --directory ../tests/fixtures/scan_pages",
            url: "http://127.0.0.1:8001/clean/index.html",
            reuseExistingServer: !process.env.CI,
            timeout: 30_000,
          },
        ],
      }),
});
