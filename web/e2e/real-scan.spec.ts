// E-05 (T041): one real scan of a local fixture page through the page. Playwright starts the server with the
// development-only --allow-loopback-scans flag and serves tests/fixtures/scan_pages on 127.0.0.1:8001.
import { expect, test } from "@playwright/test";
import { FIXTURE_SITE, scan } from "./helpers";

test("a real scan lists the page's documented failures", async ({ page }, testInfo) => {
  // Edge is a Chromium browser too, so this checks the project, not browserName.
  test.skip(testInfo.project.name !== "chromium", "One real scan is enough; the page is the same in every browser");
  test.setTimeout(60_000);
  await page.goto("/");
  await scan(page, `${FIXTURE_SITE}/images/index.html`);
  const results = page.locator("#results");
  await expect(results.getByRole("heading", { level: 3, name: "Failures", exact: true })).toBeVisible({ timeout: 40_000 });
  const group = results.getByRole("region", { name: "1.1.1 Non-text Content (Level A)" });
  await expect(group.getByText("Outcome: failed.")).toBeVisible();
  await expect(group.getByText("(rule image-alt)")).toBeVisible();
  await expect(group.getByText("(rule input-image-alt)")).toBeVisible();
  await expect(results.getByRole("heading", { level: 2 })).toHaveText(`Results for ${FIXTURE_SITE}/images/index.html`);
});
