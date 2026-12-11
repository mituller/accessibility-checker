// E-05: addresses, history and titles (US3; FR-009; research R7).
import { expect, test } from "@playwright/test";
import { search } from "./helpers";

const heading = (name: string | RegExp) => ({ level: 2 as const, name });

test("an address opens its criterion", async ({ page }) => {
  await page.goto("/?q=1.4.6");
  await expect(page.getByRole("heading", heading("1.4.6 Contrast (Enhanced)"))).toBeVisible();
  await expect(page.getByRole("searchbox")).toHaveValue("1.4.6");
  await expect(page).toHaveTitle("1.4.6 Contrast (Enhanced) – WCAG lookup");
});

test("an address naming 9.9.9 shows the same not-found message as typing it", async ({ page }) => {
  await page.goto("/");
  await search(page, "9.9.9");
  await expect(page.locator("#results").getByText(/No success criterion matches/)).toBeVisible();
  const typed = (await page.locator("#results").textContent()) ?? "";
  await page.goto("/?q=9.9.9");
  await expect(page.locator("#results")).toHaveText(typed);
  await expect(page).toHaveTitle("Search: 9.9.9 – WCAG lookup");
});

test("back and forward restore each lookup and its title, and choosing a match doesn't reload", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle("WCAG lookup");
  await search(page, "1.4.3");
  await expect(page.getByRole("heading", heading("1.4.3 Contrast (Minimum)"))).toBeVisible();
  await search(page, "contrast");
  await expect(page.getByRole("heading", heading(/criteria match “contrast”/))).toBeVisible();
  await expect(page).toHaveTitle("Search: contrast – WCAG lookup");

  // A marker on window survives only if the page isn't reloaded.
  await page.evaluate(() => {
    (window as unknown as { marker: boolean }).marker = true;
  });
  await page.getByRole("link", { name: /^1\.4\.11 Non-text Contrast/ }).click();
  await expect(page).toHaveURL(/\/\?q=1\.4\.11$/);
  await expect(page.getByRole("heading", heading("1.4.11 Non-text Contrast"))).toBeVisible();
  expect(await page.evaluate(() => (window as unknown as { marker?: boolean }).marker)).toBe(true);

  await page.goBack();
  await expect(page).toHaveURL(/\/\?q=contrast$/);
  await expect(page.getByRole("heading", heading(/criteria match “contrast”/))).toBeVisible();
  await expect(page.getByRole("searchbox")).toHaveValue("contrast");

  await page.goBack();
  await expect(page.getByRole("heading", heading("1.4.3 Contrast (Minimum)"))).toBeVisible();
  await expect(page).toHaveTitle("1.4.3 Contrast (Minimum) – WCAG lookup");

  await page.goBack();
  await expect(page).toHaveTitle("WCAG lookup");
  await expect(page.getByRole("searchbox")).toHaveValue("");

  await page.goForward();
  await expect(page.getByRole("heading", heading("1.4.3 Contrast (Minimum)"))).toBeVisible();
});
