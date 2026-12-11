// E-01: every page state passes an axe check with the WCAG 2.0, 2.1 and 2.2 A and AA rules, with no console errors
// or CSP violations, in Chromium, Firefox, WebKit and Edge. Then dark mode, forced colors and reduced motion
// (contracts/ui-states.md "Display rules").
import { expect, test } from "@playwright/test";
import { expectCleanScan, FIELD_NAME, trackProblems } from "./helpers";
import { STATES } from "./page-states";

for (const [name, setup] of Object.entries(STATES)) {
  test(`E-01 ${name} is clean`, async ({ page }) => {
    const problems = await trackProblems(page);
    await setup(page);
    await expectCleanScan(page, problems);
  });
}

test("E-01 sections come in the fixed order", async ({ page }) => {
  await STATES.results_2_1?.(page);
  const headings = await page.locator("#results h3").allTextContents();
  const order = [
    "Failures",
    "Needs human review",
    "No automated failures found",
    "Not tested automatically",
    "Obsolete",
    "Best practices (not WCAG requirements)",
  ];
  expect(headings).toEqual(order.filter((h) => headings.includes(h)));
});

test.describe("dark mode", () => {
  test.use({ colorScheme: "dark" });
  for (const name of ["results", "busy", "failed"]) {
    test(`${name} is clean in dark mode`, async ({ page }) => {
      const problems = await trackProblems(page);
      await STATES[name]?.(page);
      await expectCleanScan(page, problems);
    });
  }
});

test.describe("forced colors", () => {
  test.use({ forcedColors: "active" });
  for (const name of ["results", "busy"]) {
    test(`${name} is clean with forced colors`, async ({ page }) => {
      const problems = await trackProblems(page);
      await STATES[name]?.(page);
      await expectCleanScan(page, problems);
      const outline = await page.getByRole("textbox", { name: FIELD_NAME }).evaluate((el) => {
        (el as HTMLElement).focus();
        return getComputedStyle(el).outlineStyle;
      });
      expect(outline).not.toBe("none");
    });
  }
});

test.describe("reduced motion", () => {
  test.use({ reducedMotion: "reduce" });
  test("the spinner doesn't animate", async ({ page }) => {
    await STATES.scanning?.(page);
    const animation = await page.locator("#results svg").evaluate((el) => getComputedStyle(el).animationName);
    expect(animation).toBe("none");
  });
});
