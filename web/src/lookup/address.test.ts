// W-12: the page address and title (US3, FR-009; data-model.md `PageAddress`; research R7).
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { addressFor, queryFrom, titleFor } from "./address";
import type { LookupOutcome } from "./client";
import { fixtures } from "./fixtures";
import { initialState, type LookupFn, type LookupState } from "./state";

const found = (key: keyof typeof fixtures): LookupOutcome => ({ kind: "response", response: fixtures[key] });

function answering(...outcomes: LookupOutcome[]) {
  const queue = [...outcomes];
  return vi.fn<LookupFn>(() => {
    const next = queue.shift();
    return next ? Promise.resolve(next) : new Promise<LookupOutcome>(() => undefined);
  });
}

describe("addresses", () => {
  it.each([
    ["", null],
    ["?q=1.4.3", "1.4.3"],
    ["?q=Contrast%20(Minimum)", "Contrast (Minimum)"],
    ["?q=contrast+minimum", "contrast minimum"],
    ["?q=", null],
    ["?other=1", null],
  ])("reads %j as %j", (search, expected) => {
    expect(queryFrom(search)).toBe(expected);
  });

  it.each([
    ["", "/"],
    ["1.4.3", "/?q=1.4.3"],
    ["Contrast (Minimum)", "/?q=Contrast%20(Minimum)"],
    ["a&b=c", "/?q=a%26b%3Dc"],
  ])("writes %j as %j", (query, expected) => {
    expect(addressFor(query)).toBe(expected);
  });
});

describe("titles (R7)", () => {
  const withView = (query: string, view: LookupState["view"]): LookupState => ({ ...initialState, query, view });
  const criterionOf = (key: keyof typeof fixtures) => {
    const { criterion } = fixtures[key];
    if (!criterion) throw new Error(`${key} has no criterion`);
    return criterion;
  };

  it("names the criterion when one is found, obsolete or not", () => {
    const response = fixtures["found-1.4.3"];
    expect(titleFor(withView("1.4.3", { kind: "found", response, criterion: criterionOf("found-1.4.3") }))).toBe(
      "1.4.3 Contrast (Minimum) – WCAG lookup",
    );
    const old = fixtures["obsolete-4.1.1"];
    expect(titleFor(withView("4.1.1", { kind: "obsolete", response: old, criterion: criterionOf("obsolete-4.1.1") }))).toBe(
      "4.1.1 Parsing (Obsolete and removed) – WCAG lookup",
    );
  });

  it("names the search for other outcomes, and is plain when empty", () => {
    expect(titleFor(withView("contrast", { kind: "multiple", response: fixtures["multiple-contrast"] }))).toBe(
      "Search: contrast – WCAG lookup",
    );
    expect(titleFor(withView("9.9.9", { kind: "error" }))).toBe("Search: 9.9.9 – WCAG lookup");
    expect(titleFor(initialState)).toBe("WCAG lookup");
  });
});

describe("the page and its address", () => {
  it("looks up the address's query on load, without adding a history entry", async () => {
    window.history.replaceState(null, "", "/?q=1.4.3");
    const before = window.history.length;
    const lookupFn = answering(found("found-1.4.3"));
    render(createElement(App, { lookupFn }));
    expect(screen.getByRole("searchbox")).toHaveValue("1.4.3");
    expect(await screen.findByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeInTheDocument();
    expect(lookupFn).toHaveBeenCalledWith("1.4.3", expect.anything());
    expect(window.history.length).toBe(before);
    expect(document.title).toBe("1.4.3 Contrast (Minimum) – WCAG lookup");
  });

  it("pushes /?q=<text> on each search, but not for an input error", async () => {
    render(createElement(App, { lookupFn: answering(found("multiple-contrast"), found("found-1.4.3")) }));
    expect(document.title).toBe("WCAG lookup");
    const user = userEvent.setup();
    const before = window.history.length;
    await user.type(screen.getByRole("searchbox"), "contrast{Enter}");
    expect(window.location.search).toBe("?q=contrast");
    expect(window.history.length).toBe(before + 1);
    await waitFor(() => {
      expect(document.title).toBe("Search: contrast – WCAG lookup");
    });

    await user.click(await screen.findByRole("link", { name: "1.4.3 Contrast (Minimum), Level AA" }));
    expect(window.location.search).toBe("?q=1.4.3");
    expect(window.history.length).toBe(before + 2);
    expect(await screen.findByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeInTheDocument();

    await user.clear(screen.getByRole("searchbox"));
    await user.keyboard("{Enter}");
    expect(window.location.search).toBe("?q=1.4.3");
    expect(window.history.length).toBe(before + 2);
  });

  it("re-runs the lookup on back and forward, and empties the page at /", async () => {
    const lookupFn = answering(found("found-1.4.3"), found("found-2.4.7"));
    render(createElement(App, { lookupFn }));
    act(() => {
      window.history.pushState(null, "", "/?q=1.4.3");
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(await screen.findByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeInTheDocument();
    expect(screen.getByRole("searchbox")).toHaveValue("1.4.3");

    act(() => {
      window.history.replaceState(null, "", "/");
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(screen.queryByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeNull();
    expect(screen.getByRole("searchbox")).toHaveValue("");
    expect(document.title).toBe("WCAG lookup");
    expect(lookupFn).toHaveBeenCalledTimes(1);
  });
});
