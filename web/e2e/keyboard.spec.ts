// E-02: scan, move through the results, open a link and Try again, all by keyboard, with focus always visible
// (WCAG 2.1.1, 2.4.1, 2.4.7, 2.4.11).
import { expect, test, type Page } from "@playwright/test";
import { FIELD_NAME, mockMcp } from "./helpers";

async function expectVisibleFocus(page: Page) {
  const focus = await page.evaluate(() => {
    const el = document.activeElement;
    if (!el || el === document.body) return null;
    const style = getComputedStyle(el);
    const box = el.getBoundingClientRect();
    return {
      what: `${el.tagName.toLowerCase()}${el.id ? "#" + el.id : ""} ${el.className} "${el.textContent.trim().slice(0, 40)}"`,
      outline: style.outlineStyle !== "none" && parseFloat(style.outlineWidth) >= 2,
      inView: box.bottom > 0 && box.top < window.innerHeight && box.width > 0 && box.height > 0,
    };
  });
  expect(focus).not.toBeNull();
  expect(focus?.outline, `focus outline on ${focus?.what}`).toBe(true);
  expect(focus?.inView, `focus in view on ${focus?.what}`).toBe(true);
}

// Safari, and Playwright's WebKit, move to links and buttons with Option+Tab unless "Press Tab to highlight each
// item" is turned on; Tab alone reaches only form fields there.
let TAB = "Tab";

test.beforeEach(({ browserName }) => {
  TAB = browserName === "webkit" ? "Alt+Tab" : "Tab";
});

async function tabTo(page: Page, matches: (page: Page) => Promise<boolean>, max = 60) {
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

test("skip link first, scan by keyboard, move through the results", async ({ page }) => {
  await mockMcp(page, { fixture: "results" });
  await page.goto("/");
  await page.keyboard.press(TAB);
  await expect(page.getByRole("link", { name: "Skip to results" })).toBeFocused();
  await expectVisibleFocus(page);

  await tabTo(page, async (p) =>
    p.getByRole("textbox", { name: FIELD_NAME }).evaluate((el) => el === document.activeElement),
  );
  await page.keyboard.type("shop.example");
  // The selects are reachable by keyboard on the way to Scan. (Enter in a select doesn't submit in Firefox.)
  await tabTo(page, async (p) =>
    p.getByRole("combobox", { name: "WCAG version" }).evaluate((el) => el === document.activeElement),
  );
  await tabTo(page, async (p) => (await focusedName(p)) === "Scan");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 3, name: "Failures", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Scan" })).toBeFocused();

  await page.getByRole("link", { name: "Skip to results" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#results")).toBeFocused();
  await tabTo(page, async (p) => (await focusedName(p)) === "Understanding 3.1.1");
  await tabTo(page, async (p) => (await focusedName(p)) === "Scan from an AI tool", 300);
  await page.keyboard.press("Enter");
  await expect(page.locator("#use-from-ai-tool")).toBeFocused();
});

test("Try again works by keyboard", async ({ page }) => {
  await mockMcp(page, { status: 500 }, { fixture: "no-failures" });
  await page.goto("/");
  await page.getByRole("textbox", { name: FIELD_NAME }).fill("shop.example");
  await page.keyboard.press("Enter");
  await expect(page.locator("#results").getByText("The scan service isn't responding.")).toBeVisible();
  await tabTo(page, async (p) => (await focusedName(p)) === "Try again");
  await page.keyboard.press("Enter");
  await expect(page.getByText("No automated failures found. This doesn't mean the page meets WCAG.")).toBeVisible();
  await expect(page.locator("#results")).toBeFocused();
});
