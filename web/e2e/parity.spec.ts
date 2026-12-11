// E-02: for all 87 criteria, what the page shows equals the tool's answer: level, status, versions, W3C text,
// notes and the Understanding link (SC-001, FR-014). Chromium only; it is the same page in every browser.
import { expect, test } from "@playwright/test";
import { toolWords } from "../src/lookup/format";
import { allCriterionNumbers, search, toolAnswer } from "./helpers";

test.describe.configure({ mode: "serial" });

test("every criterion matches the tool", async ({ page, request, browserName }) => {
  test.skip(browserName !== "chromium", "Chromium only");
  test.setTimeout(240_000);
  const numbers = allCriterionNumbers();
  expect(numbers).toHaveLength(87);
  await page.goto("/");
  for (const number of numbers) {
    const answer = await toolAnswer(request, number);
    const criterion = answer.criterion;
    if (!criterion) throw new Error(`no criterion for ${number}`);
    await search(page, number);
    const results = page.locator("#results");
    await expect(results.getByRole("heading", { level: 2 })).toHaveText(`${criterion.number} ${criterion.name}`);

    const field = (label: string) => results.locator("dt", { hasText: label }).locator("xpath=following-sibling::dd[1]");
    await expect(field("Level")).toHaveText(criterion.level ?? "none (obsolete)");
    await expect(field("Status")).toHaveText(criterion.status === "obsolete" ? /^obsolete/ : "current");
    const versions = criterion.versions.length === 1 ? criterion.versions[0] ?? "" : criterion.versions.join(", ").replace(/, ([^,]*)$/, " and $1");
    await expect(field("In WCAG versions")).toHaveText(versions);

    const textRegion = results.getByRole("region", { name: "W3C text" });
    if (criterion.text.trim() === "") {
      await expect(textRegion).toHaveCount(0);
    } else {
      const shown = await textRegion.locator("p, li").allTextContents();
      expect(toolWords(shown.join(" ")), `${number} text`).toBe(toolWords(criterion.text));
    }

    const notesRegion = results.getByRole("region", { name: "Notes (W3C)" });
    if (criterion.notes.length === 0) {
      await expect(notesRegion).toHaveCount(0);
    } else {
      const items = notesRegion.locator(":scope > ol > li");
      await expect(items).toHaveCount(criterion.notes.length);
      for (const [i, note] of criterion.notes.entries()) {
        const shown = await items.nth(i).locator("p, li").allTextContents();
        expect(toolWords(shown.join(" ")), `${number} note ${i + 1}`).toBe(toolWords(note));
      }
    }

    await expect(
      results.getByRole("link", { name: `Understanding ${criterion.number} ${criterion.name} (W3C)` }),
    ).toHaveAttribute("href", criterion.understanding_url);
  }
});
