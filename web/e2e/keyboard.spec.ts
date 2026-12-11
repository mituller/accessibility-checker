// E-03: everything works by keyboard, focus is always visible, and the skip link works (US1 #5; SC-002;
// WCAG 2.1.1, 2.4.1, 2.4.7, 2.4.11).
import { expect, test, type Page } from "@playwright/test";
import { FIELD_NAME, scriptMcp } from "./helpers";

async function expectVisibleFocus(page: Page) {
  const focus = await page.evaluate(() => {
    const el = document.activeElement;
    if (!el || el === document.body) return null;
    const style = getComputedStyle(el);
    const box = el.getBoundingClientRect();
    return {
      outline: style.outlineStyle !== "none" && parseFloat(style.outlineWidth) >= 2,
      inView: box.bottom > 0 && box.top < window.innerHeight && box.width > 0 && box.height > 0,
    };
  });
  expect(focus).not.toBeNull();
  expect(focus?.outline).toBe(true);
  expect(focus?.inView).toBe(true);
}

// Safari, and Playwright's WebKit, move to links and buttons with Option+Tab unless "Press Tab to highlight each
// item" is turned on; Tab alone reaches only text fields there.
let TAB = "Tab";

test.beforeEach(({ browserName }) => {
  TAB = browserName === "webkit" ? "Alt+Tab" : "Tab";
});

async function tabTo(page: Page, matches: (page: Page) => Promise<boolean>, max = 40) {
  for (let i = 0; i < max; i++) {
    await page.keyboard.press(TAB);
    await expectVisibleFocus(page);
    if (await matches(page)) return;
  }
  throw new Error("focus never reached the target");
}

const focusedName = (page: Page) =>
  page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    return el?.getAttribute("aria-label") ?? el?.textContent.trim() ?? "";
  });

test("skip link first, search by keyboard, focus stays visible", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press(TAB);
  await expect(page.getByRole("link", { name: "Skip to results" })).toBeFocused();
  await expectVisibleFocus(page);

  await tabTo(page, async (p) => p.getByRole("searchbox", { name: FIELD_NAME }).evaluate((el) => el === document.activeElement));
  await page.keyboard.type("1.4.3");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeVisible();
  await expect(page.getByRole("searchbox", { name: FIELD_NAME })).toBeFocused();

  // The skip link moves to the results.
  await page.getByRole("link", { name: "Skip to results" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#results")).toBeFocused();

  // Onward to the Understanding link and the footer links.
  await tabTo(page, async (p) => (await focusedName(p)).startsWith("Understanding 1.4.3"));
  await tabTo(page, async (p) => (await focusedName(p)) === "Use it from an AI tool");
  await page.keyboard.press("Enter");
  await expect(page.locator("#use-from-ai-tool")).toBeFocused();
});

test("Try again works by keyboard", async ({ page }) => {
  await scriptMcp(page, [500]);
  await page.goto("/");
  await page.getByRole("searchbox", { name: FIELD_NAME }).fill("1.4.3");
  await page.keyboard.press("Enter");
  await expect(page.locator("#results").getByText("The lookup service isn't responding.")).toBeVisible();
  await tabTo(page, async (p) => (await focusedName(p)) === "Try again");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeVisible();
  await expect(page.locator("#results")).toBeFocused();
});

test("choose a match by keyboard", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("searchbox", { name: FIELD_NAME }).fill("contrast");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 2, name: /criteria match “contrast”/ })).toBeVisible();
  await tabTo(page, async (p) => (await focusedName(p)).startsWith("1.4.6 Contrast (Enhanced)"));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 2, name: "1.4.6 Contrast (Enhanced)" })).toBeVisible();
});
