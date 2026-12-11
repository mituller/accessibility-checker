// No cookies, no storage, and requests only to / and /mcp on the page's own origin (contracts/ui-states.md).
import { expect, test } from "@playwright/test";
import { mockMcp, scan } from "./helpers";

test("a scan leaves nothing behind and talks only to its own origin", async ({ page, context, baseURL }) => {
  await mockMcp(page, { fixture: "results" });
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  await page.goto("/");
  await scan(page, "shop.example");
  await expect(page.getByRole("heading", { level: 3, name: "Failures", exact: true })).toBeVisible();

  expect(await context.cookies()).toEqual([]);
  const storage = await page.evaluate(async () => ({
    local: localStorage.length,
    session: sessionStorage.length,
    databases: "databases" in indexedDB ? (await indexedDB.databases()).length : 0,
  }));
  expect(storage).toEqual({ local: 0, session: 0, databases: 0 });

  const origin = new URL(baseURL ?? "").origin;
  const paths = requests.map((url) => {
    const parsed = new URL(url);
    expect(parsed.origin).toBe(origin);
    return parsed.pathname;
  });
  expect(new Set(paths)).toEqual(new Set(["/", "/mcp"]));
});
