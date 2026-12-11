// E-03: no horizontal scrolling at 320 CSS pixels wide (the same as 1280 wide at 400% zoom), and the WCAG 1.4.12
// text-spacing overrides cause no clipping, in every state (WCAG 1.4.10, 1.4.12).
import { expect, test, type Page } from "@playwright/test";
import { STATES } from "./page-states";

const TEXT_SPACING = `* { line-height: 1.5 !important; letter-spacing: 0.12em !important;
  word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }`;

async function expectNoHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

async function expectNoClippedText(page: Page) {
  const clipped = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>("body *")]
      .filter((el) => {
        const style = getComputedStyle(el);
        const hides = ["hidden", "clip"].includes(style.overflowX) || ["hidden", "clip"].includes(style.overflowY);
        if (!hides || el.closest(".sr-only") || el.classList.contains("sr-only")) return false;
        return el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1;
      })
      .map((el) => el.outerHTML.slice(0, 120)),
  );
  expect(clipped).toEqual([]);
}

for (const viewport of [
  { width: 320, height: 640 },
  { width: 320, height: 256 },
]) {
  test.describe(`at ${String(viewport.width)} × ${String(viewport.height)}`, () => {
    // The text-spacing overrides are an injected style, which the page's CSP would otherwise block.
    test.use({ viewport, bypassCSP: true });
    for (const [name, setup] of Object.entries(STATES)) {
      test(`${name}: no horizontal scroll, and text spacing doesn't clip`, async ({ page }) => {
        await setup(page);
        await expectNoHorizontalScroll(page);
        await page.addStyleTag({ content: TEXT_SPACING });
        await expectNoHorizontalScroll(page);
        await expectNoClippedText(page);
      });
    }
  });
}
