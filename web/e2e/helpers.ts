// Shared helpers for the end-to-end tests (plan Test Plan, E-01 to E-11).
import AxeBuilder from "@axe-core/playwright";
import { expect, type APIRequestContext, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import type { LookupResponse } from "../src/lookup/types";

export const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"];
export const FIELD_NAME = "Criterion number or name";
const EXPECTED_NETWORK_LOG = /^Failed to load resource: the server responded with a status of (429|500)\b/;

/** Every criterion number in the bundled WCAG data, in order (87). */
export function allCriterionNumbers(): string[] {
  const file = path.join(import.meta.dirname, "..", "..", "src", "a11y_audit", "data", "wcag", "wcag.json");
  const data = JSON.parse(readFileSync(file, "utf8")) as {
    principles: { guidelines: { successcriteria: { num: string }[] }[] }[];
  };
  return data.principles.flatMap((p) => p.guidelines.flatMap((g) => g.successcriteria.map((s) => s.num)));
}

/**
 * Collect console errors, page errors and CSP violations, so a state that "looks fine" but logs an error or is
 * blocked by the Content Security Policy fails its scan (E-01, analysis U2). Call before page.goto.
 */
export async function trackProblems(page: Page): Promise<() => Promise<string[]>> {
  const problems: string[] = [];
  page.on("console", (message) => {
    // The browser itself logs the refused or failed /mcp responses that the busy and error states simulate.
    if (message.type() === "error" && !EXPECTED_NETWORK_LOG.test(message.text())) {
      problems.push(`console.error: ${message.text()}`);
    }
  });
  page.on("pageerror", (error) => {
    problems.push(`page error: ${error.message}`);
  });
  await page.addInitScript(() => {
    const store: string[] = [];
    (window as unknown as { __cspViolations: string[] }).__cspViolations = store;
    document.addEventListener("securitypolicyviolation", (event) => {
      store.push(`CSP ${event.violatedDirective}: ${event.blockedURI}`);
    });
  });
  return async () => {
    const csp = await page.evaluate(() => (window as unknown as { __cspViolations?: string[] }).__cspViolations ?? []);
    return [...problems, ...csp];
  };
}

/** Axe scan with the WCAG 2.0, 2.1 and 2.2 A and AA rules, plus the collected console and CSP problems. */
export async function expectCleanScan(page: Page, problems: () => Promise<string[]>): Promise<void> {
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  const violations = results.violations.map(
    (v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(", ")})`,
  );
  expect(violations).toEqual([]);
  expect(await problems()).toEqual([]);
}

export async function search(page: Page, text: string): Promise<void> {
  const field = page.getByRole("searchbox", { name: FIELD_NAME });
  await field.fill(text);
  await page.getByRole("button", { name: "Look up" }).click();
}

/** The tool's own answer for `query`, from the same server, as an MCP client would get it. */
export async function toolAnswer(request: APIRequestContext, query: string): Promise<LookupResponse> {
  const response = await request.post("/mcp", {
    headers: { Accept: "application/json, text/event-stream", "Content-Type": "application/json" },
    data: {
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: { name: "get_criterion", arguments: { query } },
    },
  });
  expect(response.status()).toBe(200);
  const body = (await response.json()) as { result: { structuredContent: LookupResponse } };
  return body.result.structuredContent;
}

/** Answer /mcp with these HTTP statuses in turn, then let requests through to the real server. */
export async function scriptMcp(page: Page, statuses: number[]): Promise<{ count: () => number }> {
  let calls = 0;
  const queue = [...statuses];
  await page.route("**/mcp", async (route: Route) => {
    calls++;
    const status = queue.shift();
    if (status === undefined) {
      await route.continue();
      return;
    }
    await route.fulfill({ status, contentType: "text/plain", body: status === 429 ? "Too Many Requests" : "Error" });
  });
  return { count: () => calls };
}

/** Hold /mcp requests until the returned function is called. */
export async function holdMcp(page: Page): Promise<() => void> {
  let release: () => void = () => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/mcp", async (route) => {
    await gate;
    await route.continue().catch(() => undefined);
  });
  return release;
}
