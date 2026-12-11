// How to reach each page state in a browser (contracts/ui-states.md), shared by the end-to-end specs. /mcp is
// answered from results recorded from the real tool, so these specs need no network and use none of the limit.
import { expect, type Page } from "@playwright/test";
import { FIELD_NAME, mockMcp, recorded, scan } from "./helpers";

type Setup = (page: Page) => Promise<void>;
const results = (page: Page) => page.locator("#results");

async function showing(page: Page, fixture: string) {
  await mockMcp(page, { fixture });
  await page.goto("/");
  await scan(page, "shop.example");
}

export const STATES: Record<string, Setup> = {
  idle: async (page) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  },
  scanning: async (page) => {
    await mockMcp(page, { hold: true });
    await page.goto("/");
    await scan(page, "shop.example");
    await expect(page.getByText("Scanning shop.example… This can take up to 25 seconds.")).toBeVisible();
  },
  results: async (page) => {
    await showing(page, "results");
    await expect(page.getByRole("heading", { level: 3, name: "Failures", exact: true })).toBeVisible();
  },
  results_2_1: async (page) => {
    await showing(page, "results-many");
    await expect(page.getByRole("heading", { level: 3, name: "Obsolete" })).toBeVisible();
  },
  no_failures: async (page) => {
    await showing(page, "no-failures");
    await expect(page.getByText("No automated failures found. This doesn't mean the page meets WCAG.")).toBeVisible();
  },
  input_error: async (page) => {
    await page.goto("/");
    await scan(page, "   ");
    await expect(page.getByRole("textbox", { name: FIELD_NAME })).toHaveAttribute("aria-invalid", "true");
  },
  refused: async (page) => {
    await showing(page, "refused-address-not-allowed");
    await expect(results(page).getByText(recorded("refused-address-not-allowed").message)).toBeVisible();
  },
  failed: async (page) => {
    await showing(page, "failed-unreachable");
    await expect(results(page).getByText(recorded("failed-unreachable").message)).toBeVisible();
  },
  busy: async (page) => {
    await mockMcp(page, { status: 429 });
    await page.goto("/");
    await scan(page, "shop.example");
    await expect(results(page).getByText("The scanner is busy")).toBeVisible();
  },
  error: async (page) => {
    await mockMcp(page, { status: 500 });
    await page.goto("/");
    await scan(page, "shop.example");
    await expect(results(page).getByText("The scan service isn't responding. Try again in a minute.")).toBeVisible();
  },
};
