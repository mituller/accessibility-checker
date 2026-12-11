// E-09: with JavaScript turned off, the page says it needs JavaScript and links to the MCP address and README
// (spec Edge Cases). Playwright's text and role queries skip <noscript>, so this selects it directly.
import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false });

test("the noscript message and links show", async ({ page }) => {
  await page.goto("/");
  const message = page.locator("noscript p");
  await expect(message).toBeVisible();
  await expect(message).toContainText("This page needs JavaScript.");
  await expect(message.locator('a[href="/mcp"]')).toHaveText("this site's /mcp address");
  await expect(message.locator('a[href^="https://github.com/mituller/accessibility-checker"]')).toBeVisible();
});
