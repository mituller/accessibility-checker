// E-06: the deploy's page check (research R10). Run with BASE_URL set to the live origin, by
// `scripts/remote_check.py --page`. It opens the address that scans the page's own address, as a shared link would,
// so one check proves the page, the tool, Chromium in Lambda and the proxy. It uses one of the 10 scans a minute
// and one of the 100 a day. If the day's scans are already used up, the page's daily-limit message still proves the
// page, the tool and the limit store work, so the check passes with a warning rather than rolling back a good deploy.
import { expect, test } from "@playwright/test";

test("the live page scans its own address", async ({ page, baseURL }, testInfo) => {
  test.skip(testInfo.project.name !== "chromium", "The deploy check runs in Chromium only");
  test.setTimeout(60_000);
  const self = `${new URL(baseURL ?? "").origin}/`;
  await page.goto(`/?url=${encodeURIComponent(self)}`);
  await expect(page.getByRole("heading", { level: 1, name: "Scan a web page for WCAG failures" })).toBeVisible();
  const results = page.getByRole("heading", { level: 2, name: `Results for ${self}` });
  const dailyLimit = page.getByText(/today's 100 scans/);
  await expect(results.or(dailyLimit)).toBeVisible({ timeout: 40_000 });
  if (await dailyLimit.isVisible()) {
    const warning = "Today's 100 scans are used up, so the scan itself wasn't checked; Chromium in Lambda is unproven.";
    testInfo.annotations.push({ type: "warning", description: warning });
    console.warn(`WARNING: ${warning}`);
    return;
  }
  await expect(page.locator("#results").getByText(/^WCAG 2\.2, levels A and AA: /)).toBeVisible();
});
