// T052, SC-006: for each fixture page, what the page shows (criteria, outcomes, rule ids, locators) equals the
// tool's structuredContent for the same address and target, from the same server. Chromium only.
import { expect, test } from "@playwright/test";
import { FIXTURE_SITE, scan, toolAnswer } from "./helpers";

// Four pages: each is scanned twice (tool and page), and with the real-scan spec that stays within the shared limit
// of 10 scans a minute.
const PAGES = ["images", "lang-and-ids", "frames", "clean"];

test.describe.configure({ mode: "serial" });

test("the page and the tool report the same findings", async ({ page, request }, testInfo) => {
  // Edge is a Chromium browser too, so this checks the project, not browserName.
  test.skip(testInfo.project.name !== "chromium", "Chromium only");
  test.setTimeout(PAGES.length * 60_000);
  await page.goto("/");
  for (const name of PAGES) {
    const url = `${FIXTURE_SITE}/${name}/index.html`;
    const answer = await toolAnswer(request, url);
    expect(answer.outcome, name).toBe("completed");
    await scan(page, url);
    const results = page.locator("#results");
    await expect(results.getByRole("heading", { level: 2 })).toHaveText(`Results for ${answer.final_url ?? url}`, {
      timeout: 40_000,
    });
    for (const criterion of answer.criteria.filter((c) => c.outcome === "failed" || c.outcome === "needs_review")) {
      const title = `${criterion.number} ${criterion.name} (Level ${criterion.level ?? ""})`;
      const group = results.getByRole("region", { name: title });
      await expect(group.getByText(`Outcome: ${criterion.outcome === "failed" ? "failed" : "needs human review"}.`)).toBeVisible();
      const rules = await group.locator("li > p .text-muted-foreground").allTextContents();
      expect(rules, `${name} ${criterion.number} rules`).toEqual(criterion.findings.map((f) => `(rule ${f.rule_id})`));
      const locators = await group.locator("dt:text-is('Element') + dd code").allTextContents();
      expect(locators, `${name} ${criterion.number} locators`).toEqual(criterion.findings.map((f) => f.locator));
    }
    const shownBest = await results.locator("section[aria-labelledby='section-best-practices'] h4").allTextContents();
    expect(shownBest.length, `${name} best practices`).toBe(answer.best_practices.length);
  }
});
