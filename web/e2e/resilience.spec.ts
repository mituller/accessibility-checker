// E-06: a refused lookup is retried once; a second refusal shows busy with Try again; errors show at once
// (FR-012; research R6). /mcp is intercepted; later requests reach the real server.
import { expect, test } from "@playwright/test";
import { scriptMcp, search } from "./helpers";

const RESULT = { level: 2, name: "1.4.3 Contrast (Minimum)" } as const;

test("429 then 200: one quiet retry, then the result", async ({ page }) => {
  const mcp = await scriptMcp(page, [429]);
  await page.goto("/");
  await search(page, "1.4.3");
  await expect(page.getByRole("heading", RESULT)).toBeVisible({ timeout: 10_000 });
  expect(mcp.count()).toBe(2);
  await expect(page.locator("#results").getByText("The service is busy")).toHaveCount(0);
});

test("429 twice: busy, and Try again works", async ({ page }) => {
  const mcp = await scriptMcp(page, [429, 429]);
  await page.goto("/");
  await search(page, "1.4.3");
  await expect(page.locator("#results").getByText("The service is busy. Try again in a few seconds.")).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(3000);
  expect(mcp.count()).toBe(2);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", RESULT)).toBeVisible();
  expect(mcp.count()).toBe(3);
});

test("500: error at once, no retry", async ({ page }) => {
  const mcp = await scriptMcp(page, [500]);
  await page.goto("/");
  await search(page, "1.4.3");
  await expect(page.locator("#results").getByText("The lookup service isn't responding.")).toBeVisible();
  await page.waitForTimeout(2500);
  expect(mcp.count()).toBe(1);
});
