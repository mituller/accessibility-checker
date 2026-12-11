// The page as a whole (US1; W-10, W-11; FR-008, FR-011, FR-012; contracts/ui-states.md).
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";
import type { LookupOutcome } from "./lookup/client";
import { fixtures } from "./lookup/fixtures";
import messages from "./lookup/messages.json";
import type { LookupFn } from "./lookup/state";
import { expectNoAxeViolations } from "./test/axe";

function answering(...outcomes: LookupOutcome[]) {
  const queue = [...outcomes];
  return vi.fn<LookupFn>(() => {
    const next = queue.shift();
    return next ? Promise.resolve(next) : new Promise<LookupOutcome>(() => undefined);
  });
}

async function searchFor(text: string) {
  const user = userEvent.setup();
  const field = screen.getByRole("searchbox", { name: "Criterion number or name" });
  await user.clear(field);
  if (text !== "") await user.type(field, text);
  await user.click(screen.getByRole("button", { name: "Look up" }));
  return user;
}

const liveRegion = () => screen.getByRole("status");

describe("idle page", () => {
  it("has the heading, labeled search, skip link, landmarks and footer links", async () => {
    const { container } = render(<App lookupFn={answering()} />);
    expect(screen.getByRole("heading", { level: 1, name: "Look up a WCAG success criterion" })).toBeInTheDocument();
    const field = screen.getByRole("searchbox", { name: "Criterion number or name" });
    expect(field).toHaveAccessibleDescription("For example 1.4.3, or Contrast (Minimum)");
    expect(screen.getByRole("search")).toContainElement(field);
    expect(screen.getByRole("button", { name: "Look up" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Skip to results" })).toHaveAttribute("href", "#results");
    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("main")).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Project README" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "WCAG 2.2 (W3C)" })).toBeInTheDocument();
    expect(screen.getByText(/claude mcp add --transport http a11y-audit http:\/\/localhost(:\d+)?\/mcp/)).toBeInTheDocument();
    expect(liveRegion()).toHaveTextContent("");
    await expectNoAxeViolations(container);
  });
});

describe("found", () => {
  it("shows the criterion and announces it without moving focus", async () => {
    const lookupFn = answering({ kind: "response", response: fixtures["found-1.4.3"] });
    const { container } = render(<App lookupFn={lookupFn} />);
    await searchFor("1.4.3");
    expect(lookupFn).toHaveBeenCalledWith("1.4.3", expect.anything());
    expect(await screen.findByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent("Found 1.4.3 Contrast (Minimum)");
    });
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Look up" }));
    expect(screen.getByRole("region", { name: "1.4.3 Contrast (Minimum)" })).toHaveAttribute("id", "results");
    await expectNoAxeViolations(container);
  });
});

describe("busy and error", () => {
  it("shows the busy warning with Try again, which re-runs the lookup", async () => {
    const lookupFn = answering({ kind: "busy" }, { kind: "response", response: fixtures["found-1.4.3"] });
    const { container } = render(<App lookupFn={lookupFn} />);
    const user = await searchFor("1.4.3");
    expect(await screen.findByText("The service is busy. Try again in a few seconds.")).toBeInTheDocument();
    expect(screen.getByText("Warning:")).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent("Warning: The service is busy. Try again in a few seconds.");
    });
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(lookupFn).toHaveBeenCalledTimes(2);
    expect(await screen.findByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeInTheDocument();
    // The Try again button is gone, so focus is kept in the results region.
    expect(document.activeElement).toHaveAttribute("id", "results");
  });

  it("shows the error with Try again", async () => {
    const { container } = render(<App lookupFn={answering({ kind: "error", reason: "http_500" })} />);
    await searchFor("1.4.3");
    expect(await screen.findByText("The lookup service isn't responding.")).toBeInTheDocument();
    expect(screen.getByText("Error:")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent("Error: The lookup service isn't responding.");
    });
    await expectNoAxeViolations(container);
  });
});

describe("working", () => {
  it("says Working… after 1 second, and announces the lookup", async () => {
    const { container } = render(<App lookupFn={answering()} />);
    await searchFor("contrast");
    expect(screen.queryByText("Working…")).toBeNull();
    expect(await screen.findByText("Working…", {}, { timeout: 2000 })).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent("Looking up contrast…");
    });
    expect(screen.getByRole("searchbox", { name: "Criterion number or name" })).toBeEnabled();
    await expectNoAxeViolations(container);
  });
});

describe("US2 outcomes", () => {
  it("not found: a warning with the tool's message, announced", async () => {
    const { container } = render(
      <App lookupFn={answering({ kind: "response", response: fixtures["not-found-9.9.9"] })} />,
    );
    await searchFor("9.9.9");
    expect(await screen.findByText(fixtures["not-found-9.9.9"].message)).toBeInTheDocument();
    expect(screen.getByText("Warning:")).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent("No criterion matches 9.9.9");
    });
    await expectNoAxeViolations(container);
  });

  it("several matches: the list, announced", async () => {
    render(<App lookupFn={answering({ kind: "response", response: fixtures["multiple-contrast"] })} />);
    await searchFor("contrast");
    expect(await screen.findByRole("heading", { level: 2, name: "3 criteria match “contrast”" })).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent("3 criteria match contrast");
    });
  });

  it("obsolete: announced as obsolete", async () => {
    render(<App lookupFn={answering({ kind: "response", response: fixtures["obsolete-4.1.1"] })} />);
    await searchFor("4.1.1");
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent("Found 4.1.1 Parsing (Obsolete and removed), obsolete");
    });
  });

  it.each([
    ["an empty search", "", messages.empty],
    ["201 characters", "x".repeat(201), messages.tooLong],
  ])("input error for %s: the field is marked, the error is linked and announced, nothing is sent", async (_n, text, expected) => {
    const lookupFn = answering();
    const { container } = render(<App lookupFn={lookupFn} />);
    await searchFor(text);
    const field = screen.getByRole("searchbox", { name: "Criterion number or name" });
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription(`For example 1.4.3, or Contrast (Minimum) Error: ${expected}`);
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent(`Error: ${expected}`);
    });
    expect(lookupFn).not.toHaveBeenCalled();
    await expectNoAxeViolations(container);
  });
});
