// E-10: the deploy's page check (research R9; FR-015). Run with BASE_URL set to the live origin, by
// `scripts/remote_check.py --page`. It opens the address for 1.4.3, as a shared link would.
import { expect, test } from "@playwright/test";

test("the live page looks up 1.4.3", async ({ page, browserName }) => {
  test.skip(browserName !== "chromium", "The deploy check runs in Chromium only");
  await page.goto("/?q=1.4.3");
  await expect(page.getByRole("heading", { level: 1, name: "Look up a WCAG success criterion" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeVisible({
    timeout: 20_000,
  });
  await expect(page.getByText("The visual presentation of text and images of text has a contrast ratio")).toBeVisible();
});
