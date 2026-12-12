// T037 and T044: a finished scan's heading, summary, sections and findings (contracts/ui-states.md `results`).
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { expectNoAxeViolations } from "@/test/axe";
import { fixture } from "@/scan/fixtures";
import { ResultsView } from "./ResultsView";

const ORDER = [
  "Failures",
  "Needs human review",
  "No automated failures found",
  "Not tested automatically",
  "Obsolete",
  "Best practices (not WCAG requirements)",
];

function sectionHeadings(): string[] {
  return screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
}

describe("ResultsView", () => {
  it("shows the heading, target, time and summary", async () => {
    const response = fixture("results");
    const { container } = render(<ResultsView response={response} />);
    expect(
      screen.getByRole("heading", { level: 2, name: "Results for https://shop.example/lang-and-ids/index.html" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/WCAG 2\.2, levels A and AA\. Scanned/)).toBeInTheDocument();
    expect(container.querySelector("time")).toHaveAttribute("datetime", "2026-12-11T15:04:05Z");
    expect(screen.getByText(response.summary?.text ?? "")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("lists sections as headings in the fixed order", () => {
    render(<ResultsView response={fixture("results")} />);
    const headings = sectionHeadings();
    expect(headings).toEqual(ORDER.filter((h) => headings.includes(h)));
    expect(headings).toEqual([
      "Failures",
      "Needs human review",
      "No automated failures found",
      "Not tested automatically",
      "Best practices (not WCAG requirements)",
    ]);
  });

  it("shows an h4 per failed criterion with its findings in words", () => {
    render(<ResultsView response={fixture("results")} />);
    const group = screen.getByRole("region", { name: "3.1.1 Language of Page (Level A)" });
    expect(within(group).getByRole("heading", { level: 4 })).toBeInTheDocument();
    expect(within(group).getByText(/Outcome: failed\./)).toBeInTheDocument();
    expect(within(group).getByRole("link", { name: "Understanding 3.1.1" })).toHaveAttribute(
      "href",
      "https://www.w3.org/WAI/WCAG22/Understanding/language-of-page.html",
    );
    expect(within(group).getByText("html")).toBeInTheDocument();
    const code = group.querySelectorAll("code");
    expect([...code].some((c) => c.textContent.startsWith("<html"))).toBe(true);
    expect(within(group).getByText("automated")).toBeInTheDocument();
    expect(within(group).getByText("serious")).toBeInTheDocument();
    expect(within(group).getByText(/Fix any of the following/)).toBeInTheDocument();
  });

  it("labels review findings in words", () => {
    render(<ResultsView response={fixture("results")} />);
    const group = screen.getByRole("region", { name: "4.1.2 Name, Role, Value (Level A)" });
    expect(within(group).getByText(/Outcome: needs human review\./)).toBeInTheDocument();
    expect(within(group).getAllByText("partially automated, needs human review").length).toBeGreaterThan(0);
  });

  it("lists clean and untested criteria as links", () => {
    render(<ResultsView response={fixture("results")} />);
    const untested = screen.getByRole("region", { name: "Not tested automatically" });
    expect(within(untested).getByRole("link", { name: "2.4.7 Focus Visible (Level AA)" })).toBeInTheDocument();
    const clean = screen.getByRole("region", { name: "No automated failures found" });
    expect(within(clean).getAllByRole("link").length).toBeGreaterThan(0);
  });

  it("keeps best practices apart", () => {
    render(<ResultsView response={fixture("results")} />);
    const best = screen.getByRole("region", { name: "Best practices (not WCAG requirements)" });
    expect(within(best).getByText(/aren't WCAG requirements/)).toBeInTheDocument();
    expect(within(best).getByRole("heading", { level: 4, name: /\(rule region\)$/ })).toBeInTheDocument();
  });

  it("says when a list was cut", () => {
    const base = fixture("results");
    const criteria = base.criteria.map((c) => (c.number === "3.1.1" ? { ...c, findings_total: 27 } : c));
    render(<ResultsView response={{ ...base, criteria }} />);
    expect(screen.getByText("And 26 more not listed.")).toBeInTheDocument();
  });

  it("shows the obsolete section for 2.1", async () => {
    const { container } = render(<ResultsView response={fixture("results-many")} />);
    const obsolete = screen.getByRole("region", { name: "Obsolete" });
    expect(within(obsolete).getByRole("link", { name: /^4\.1\.1 Parsing/ })).toBeInTheDocument();
    expect(sectionHeadings().indexOf("Obsolete")).toBeGreaterThan(sectionHeadings().indexOf("Not tested automatically"));
    await expectNoAxeViolations(container);
  });

  it("puts the no-failures sentence first", async () => {
    const { container } = render(<ResultsView response={fixture("no-failures")} />);
    const sentence = screen.getByText("No automated failures found. This doesn't mean the page meets WCAG.");
    const summary = screen.getByText(/^WCAG 2\.2, levels A and AA: No automated failures found\./);
    expect(sentence.compareDocumentPosition(summary) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(sectionHeadings()).not.toContain("Failures");
    await expectNoAxeViolations(container);
  });

  it("warns when the page didn't finish loading or had frames from other sites", () => {
    render(<ResultsView response={fixture("not-loaded")} />);
    expect(screen.getByText(/didn't finish loading/, { selector: "p" })).toBeInTheDocument();
    render(<ResultsView response={fixture("results-frames")} />);
    expect(screen.getByText(/1 frame from another site wasn't scanned\./, { selector: "p" })).toBeInTheDocument();
  });

  it("shows the level-A target", () => {
    render(<ResultsView response={fixture("results-level-a")} />);
    expect(screen.getByText(/WCAG 2\.2, level A only\. Scanned/)).toBeInTheDocument();
  });

  describe("colors (failures red, review yellow, no automated failures green)", () => {
    it("marks a failed criterion red, with words and an icon", () => {
      render(<ResultsView response={fixture("results")} />);
      const group = screen.getByRole("region", { name: "3.1.1 Language of Page (Level A)" });
      expect(group).toHaveClass("border-s-error-border");
      const badge = within(group).getByText("Outcome: failed.").closest("[data-outcome]");
      expect(badge).toHaveAttribute("data-outcome", "failed");
      expect(badge).toHaveClass("bg-error-bg", "text-error");
      expect(badge?.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    });

    it("marks a needs-review criterion yellow, with words and an icon", () => {
      render(<ResultsView response={fixture("results")} />);
      const group = screen.getByRole("region", { name: "4.1.2 Name, Role, Value (Level A)" });
      expect(group).toHaveClass("border-s-warning-border");
      const badge = within(group).getByText("Outcome: needs human review.").closest("[data-outcome]");
      expect(badge).toHaveClass("bg-warning-bg", "text-warning");
      expect(badge?.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    });

    it("puts each colored section's icon beside its heading, without changing the heading's name", () => {
      render(<ResultsView response={fixture("results")} />);
      for (const [name, color] of [
        ["Failures", "text-error-border"],
        ["Needs human review", "text-warning-border"],
        ["No automated failures found", "text-success-border"],
      ] as const) {
        const heading = screen.getByRole("heading", { level: 3, name });
        expect(heading.querySelector(`svg.${color}[aria-hidden='true']`)).not.toBeNull();
      }
      const untested = screen.getByRole("heading", { level: 3, name: "Not tested automatically" });
      expect(untested.querySelector("svg")).toBeNull();
    });

    it("shows no automated failures in green, without claiming the page passes", async () => {
      const { container } = render(<ResultsView response={fixture("no-failures")} />);
      const note = container.querySelector("[data-outcome='no_automated_failures']");
      expect(note).toHaveClass("bg-success-bg", "text-success");
      expect(note).toHaveTextContent("No automated failures found. This doesn't mean the page meets WCAG.");
      expect(container.textContent).not.toMatch(/\bpass(es|ed)?\b/i);
      await expectNoAxeViolations(container);
    });
  });
});
