// E-01 and E-07: every page state passes an axe scan with the WCAG 2.0, 2.1 and 2.2 A and AA rules, with no
// console errors or CSP violations, in Chromium, Firefox, WebKit and Edge (SC-002). Then dark mode, forced colors
// and reduced motion (contracts/ui-states.md "Display rules").
import { expect, test } from "@playwright/test";
import { expectCleanScan, trackProblems } from "./helpers";
import { STATES } from "./page-states";

for (const [name, setup] of Object.entries(STATES)) {
  test(`E-01 ${name} is clean`, async ({ page }) => {
    const problems = await trackProblems(page);
    await setup(page);
    await expectCleanScan(page, problems);
  });
}

test.describe("E-07 dark mode", () => {
  test.use({ colorScheme: "dark" });
  for (const name of ["found", "busy"]) {
    test(`${name} is clean in dark mode`, async ({ page }) => {
      const problems = await trackProblems(page);
      await STATES[name]?.(page);
      await expectCleanScan(page, problems);
    });
  }
});

test.describe("E-07 forced colors", () => {
  test.use({ forcedColors: "active" });
  for (const name of ["found", "busy"]) {
    test(`${name} is clean with forced colors`, async ({ page }) => {
      const problems = await trackProblems(page);
      await STATES[name]?.(page);
      await expectCleanScan(page, problems);
      // A focused text field always matches :focus-visible; a script-focused button may not.
      const outline = await page.getByRole("searchbox").evaluate((el) => {
        (el as HTMLElement).focus();
        return getComputedStyle(el).outlineStyle;
      });
      expect(outline).not.toBe("none");
    });
  }
});

test.describe("E-07 reduced motion", () => {
  test.use({ reducedMotion: "reduce" });
  test("the spinner doesn't animate", async ({ page }) => {
    await STATES.working?.(page);
    const animation = await page
      .locator("svg.animate-spin")
      .evaluate((el) => getComputedStyle(el).animationName);
    expect(animation).toBe("none");
  });
});
