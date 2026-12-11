// E-04: addresses, history and titles (FR-019; data-model.md PageAddress).
import { expect, test } from "@playwright/test";
import { FIELD_NAME, mockMcp, scan } from "./helpers";

test("an address opens its scan, with its target", async ({ page }) => {
  const mcp = await mockMcp(page, { fixture: "results-many" });
  const requests: unknown[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/mcp")) requests.push(request.postDataJSON());
  });
  await page.goto("/?url=https%3A%2F%2Fshop.example%2Fimages%2F&version=2.1&level=A");
  await expect(page.getByRole("heading", { level: 3, name: "Obsolete" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: FIELD_NAME })).toHaveValue("https://shop.example/images/");
  await expect(page.getByRole("combobox", { name: "WCAG version" })).toHaveValue("2.1");
  await expect(page.getByRole("combobox", { name: "Level" })).toHaveValue("A");
  await expect(page).toHaveTitle("Scan of shop.example – WCAG scanner");
  expect(mcp.count()).toBe(1);
  expect(requests[0]).toMatchObject({
    params: { name: "scan_page", arguments: { url: "https://shop.example/images/", wcag_version: "2.1", level: "A" } },
  });
});

test("an invalid version in the address is an input error, and nothing is sent", async ({ page }) => {
  const mcp = await mockMcp(page, { fixture: "results" });
  await page.goto("/?url=shop.example&version=9");
  await expect(page.getByRole("search").getByText(/The WCAG version in the address isn't one this scanner checks/)).toBeVisible();
  await expect(page.getByRole("textbox", { name: FIELD_NAME })).toHaveAttribute("aria-invalid", "true");
  expect(mcp.count()).toBe(0);
});

test("back and forward rescan, and the title follows", async ({ page }) => {
  const mcp = await mockMcp(page, { fixture: "results" }, { fixture: "no-failures" }, { fixture: "results" },
    { fixture: "no-failures" });
  await page.goto("/");
  await expect(page).toHaveTitle("WCAG scanner");
  await scan(page, "first.example");
  await expect(page.getByRole("heading", { level: 3, name: "Failures", exact: true })).toBeVisible();
  await scan(page, "second.example");
  await expect(page.getByText("No automated failures found. This doesn't mean the page meets WCAG.")).toBeVisible();
  await expect(page).toHaveTitle("Scan of second.example – WCAG scanner");
  await expect(page).toHaveURL(/\?url=second\.example&version=2\.2&level=AA$/);

  await page.goBack();
  await expect(page).toHaveURL(/\?url=first\.example/);
  await expect(page.getByRole("textbox", { name: FIELD_NAME })).toHaveValue("first.example");
  await expect(page.getByRole("heading", { level: 3, name: "Failures", exact: true })).toBeVisible();
  expect(mcp.count()).toBe(3);

  await page.goBack();
  await expect(page).toHaveTitle("WCAG scanner");
  await expect(page.getByRole("textbox", { name: FIELD_NAME })).toHaveValue("");

  await page.goForward();
  await expect(page.getByRole("textbox", { name: FIELD_NAME })).toHaveValue("first.example");
  expect(mcp.count()).toBe(4);
});
