// E-11: the page follows the tool's matching rules for numbers, names, spacing and letter case
// (US1 scenarios 2 and 3; FR-002).
import { expect, test } from "@playwright/test";
import { search, toolAnswer } from "./helpers";

const INPUTS = ["sc 1.4.3", " 1.4.3 ", "Contrast (Minimum)", "contrast minimum", "focus visible", "FOCUS VISIBLE"];

for (const input of INPUTS) {
  test(`"${input}" shows what the tool returns`, async ({ page, request }) => {
    const answer = await toolAnswer(request, input);
    expect(answer.outcome).toBe("found");
    const criterion = answer.criterion;
    if (!criterion) throw new Error("no criterion");
    await page.goto("/");
    await search(page, input);
    await expect(
      page.getByRole("heading", { level: 2, name: `${criterion.number} ${criterion.name}` }),
    ).toBeVisible();
  });
}
