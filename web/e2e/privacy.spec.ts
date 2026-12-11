// E-08: no cookies, no storage, and requests only to / and /mcp on the page's own origin (FR-013).
import { expect, test } from "@playwright/test";
import { search } from "./helpers";

test("a lookup leaves nothing behind and talks only to its own origin", async ({ page, context, baseURL }) => {
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  await page.goto("/");
  await search(page, "1.4.3");
  await expect(page.getByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeVisible();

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
