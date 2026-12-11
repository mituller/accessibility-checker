// How to reach each page state in a browser (contracts/ui-states.md), shared by the end-to-end specs.
import { expect, type Page } from "@playwright/test";
import { holdMcp, scriptMcp, search } from "./helpers";

type Setup = (page: Page) => Promise<void>;

export const STATES: Record<string, Setup> = {
  idle: async (page) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  },
  working: async (page) => {
    await holdMcp(page);
    await page.goto("/");
    await search(page, "1.4.3");
    await expect(page.getByText("Working…")).toBeVisible();
  },
  found: async (page) => {
    await page.goto("/");
    await search(page, "1.4.3");
    await expect(page.getByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeVisible();
  },
  obsolete: async (page) => {
    await page.goto("/");
    await search(page, "4.1.1");
    await expect(page.getByRole("heading", { level: 2, name: "4.1.1 Parsing (Obsolete and removed)" })).toBeVisible();
  },
  multiple: async (page) => {
    await page.goto("/");
    await search(page, "contrast");
    await expect(page.getByRole("heading", { level: 2, name: /criteria match “contrast”/ })).toBeVisible();
  },
  not_found: async (page) => {
    await page.goto("/");
    await search(page, "9.9.9");
    await expect(page.locator("#results").getByText(/No success criterion matches "9\.9\.9"/)).toBeVisible();
  },
  input_error: async (page) => {
    await page.goto("/");
    await search(page, "   ");
    await expect(page.getByRole("searchbox")).toHaveAttribute("aria-invalid", "true");
  },
  busy: async (page) => {
    await scriptMcp(page, [429, 429]);
    await page.goto("/");
    await search(page, "1.4.3");
    await expect(page.locator("#results").getByText("The service is busy. Try again in a few seconds.")).toBeVisible({ timeout: 10_000 });
  },
  error: async (page) => {
    await scriptMcp(page, [500]);
    await page.goto("/");
    await search(page, "1.4.3");
    await expect(page.locator("#results").getByText("The lookup service isn't responding.")).toBeVisible();
  },
};

