// Runs axe-core on rendered components with the WCAG 2.0, 2.1 and 2.2 A and AA rules (SC-002, W-10).
// A small helper instead of vitest-axe, which is no longer maintained (research R4).
import axe from "axe-core";
import { expect } from "vitest";

const WCAG_AA_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"];

export async function expectNoAxeViolations(container: Element): Promise<void> {
  const results = await axe.run(container, {
    runOnly: { type: "tag", values: WCAG_AA_TAGS },
    // jsdom has no layout or rendering, so color contrast is checked in the browser tests (E-01) instead.
    rules: { "color-contrast": { enabled: false } },
  });
  const violations = results.violations.map(
    (v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(", ")})`,
  );
  expect(violations).toEqual([]);
}
