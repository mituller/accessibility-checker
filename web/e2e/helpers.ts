// Shared helpers for the scanner page's end-to-end tests (feature 004 contracts/ui-states.md, E-01 to E-06).
import AxeBuilder from "@axe-core/playwright";
import { expect, type APIRequestContext, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import type { ScanResponse, ScanTarget } from "../src/scan/types";

export const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"];
export const FIELD_NAME = "Web page address";
export const FIXTURE_SITE = "http://127.0.0.1:8001";
const EXPECTED_NETWORK_LOG = /^Failed to load resource: the server responded with a status of (429|500)\b/;

/** A result recorded from the real tool (web/src/scan/fixtures, scripts/record_scan_fixtures.py). */
export function recorded(name: string): ScanResponse {
  const file = path.join(import.meta.dirname, "..", "src", "scan", "fixtures", `${name}.json`);
  return JSON.parse(readFileSync(file, "utf8")) as ScanResponse;
}

/**
 * Collect console errors, page errors and CSP violations, so a state that "looks fine" but logs an error or is
 * blocked by the Content Security Policy fails its check (E-01). Call before page.goto.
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

/** Axe check with the WCAG 2.0, 2.1 and 2.2 A and AA rules, plus the collected console and CSP problems. */
export async function expectCleanScan(page: Page, problems: () => Promise<string[]>): Promise<void> {
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  const violations = results.violations.map(
    (v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(", ")})`,
  );
  expect(violations).toEqual([]);
  expect(await problems()).toEqual([]);
}

export async function scan(page: Page, url: string): Promise<void> {
  await page.getByRole("textbox", { name: FIELD_NAME }).fill(url);
  await page.getByRole("button", { name: "Scan" }).click();
}

function toolBody(structuredContent: unknown): string {
  return JSON.stringify({ jsonrpc: "2.0", id: 1, result: { content: [], structuredContent, isError: false } });
}

type McpAnswer = { fixture: string } | { status: number } | { hold: true };

/** Answer /mcp with these answers in turn: a recorded result, an HTTP status, or no answer at all. */
export async function mockMcp(page: Page, ...answers: McpAnswer[]): Promise<{ count: () => number }> {
  let calls = 0;
  const queue = [...answers];
  await page.route("**/mcp", async (route: Route) => {
    calls++;
    const next = queue.shift() ?? answers.at(-1);
    if (next === undefined || "hold" in next) return; // never answered: the scanning state stays
    if ("status" in next) {
      await route.fulfill({ status: next.status, contentType: "text/plain", body: "Error" });
      return;
    }
    await route.fulfill({ status: 200, contentType: "application/json", body: toolBody(recorded(next.fixture)) });
  });
  return { count: () => calls };
}

/** The tool's own answer, from the same server, as an MCP client would get it. */
export async function toolAnswer(request: APIRequestContext, url: string, target?: ScanTarget): Promise<ScanResponse> {
  const response = await request.post("/mcp", {
    headers: { Accept: "application/json, text/event-stream", "Content-Type": "application/json" },
    data: {
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: { name: "scan_page", arguments: { url, ...(target ?? {}) } },
    },
    timeout: 40_000,
  });
  expect(response.status()).toBe(200);
  const body = (await response.json()) as { result: { structuredContent: ScanResponse } };
  return body.result.structuredContent;
}
