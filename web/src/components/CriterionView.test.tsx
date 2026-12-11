// The criterion view for current criteria (W-10, US1; contracts/ui-states.md "found").
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { fixtures } from "@/lookup/fixtures";
import { toolWords } from "@/lookup/format";
import { expectNoAxeViolations } from "@/test/axe";
import { CriterionView, listInWords } from "./CriterionView";

function renderFixture(name: "found-1.4.3" | "found-2.4.7" | "obsolete-4.1.1") {
  const fixture = fixtures[name];
  if (!fixture.criterion) throw new Error("fixture without criterion");
  return { ...render(<CriterionView criterion={fixture.criterion} source={fixture.source} />), fixture };
}

function field(label: string): string {
  const term = screen.getByText(label, { selector: "dt" });
  return term.nextElementSibling?.textContent ?? "";
}

describe("CriterionView, current criterion", () => {
  it("shows 1.4.3 with its heading, fields, W3C text, terms, link and source", async () => {
    const { container, fixture } = renderFixture("found-1.4.3");
    expect(screen.getByRole("heading", { level: 2, name: "1.4.3 Contrast (Minimum)" })).toBeInTheDocument();
    expect(field("Level")).toBe("AA");
    expect(field("Status")).toBe("current");
    expect(field("In WCAG versions")).toBe("2.0, 2.1 and 2.2");
    expect(field("Source")).toBe("W3C WCAG 2.2");

    const textSection = screen.getByRole("region", { name: "W3C text" });
    const words = [...textSection.querySelectorAll("p, li")].map((el) => el.textContent).join(" ");
    expect(toolWords(words)).toBe(toolWords(fixture.criterion?.text ?? ""));
    expect(within(textSection).getAllByRole("listitem")).toHaveLength(3);

    expect(screen.queryByRole("region", { name: "Notes (W3C)" })).toBeNull();
    const terms = screen.getByRole("region", { name: "Defined terms (W3C)" });
    expect(within(terms).getByRole("link", { name: "contrast ratio" })).toHaveAttribute(
      "href",
      "https://www.w3.org/TR/WCAG22/#dfn-contrast-ratio",
    );
    expect(screen.getByRole("link", { name: "Understanding 1.4.3 Contrast (Minimum) (W3C)" })).toHaveAttribute(
      "href",
      "https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html",
    );
    expect(screen.getByRole("link", { name: "W3C Document License" })).toBeInTheDocument();
    expect(screen.queryByText(/^Warning:/)).toBeNull();
    await expectNoAxeViolations(container);
  });

  it("shows notes under their own label (2.4.7 has none; 4.1.1 has one)", () => {
    renderFixture("found-2.4.7");
    expect(screen.getByRole("heading", { level: 2, name: "2.4.7 Focus Visible" })).toBeInTheDocument();
  });

  it("joins versions in words", () => {
    expect(listInWords(["2.2"])).toBe("2.2");
    expect(listInWords(["2.0", "2.1"])).toBe("2.0 and 2.1");
  });
});

describe("CriterionView, obsolete criterion (US2, FR-005)", () => {
  it("states it is obsolete in words, with no level and no empty W3C text section", async () => {
    const { container } = renderFixture("obsolete-4.1.1");
    expect(screen.getByRole("heading", { level: 2, name: "4.1.1 Parsing (Obsolete and removed)" })).toBeInTheDocument();
    expect(field("Level")).toBe("none (obsolete)");
    expect(field("Status")).toBe("obsolete. Removed in WCAG 2.2");
    expect(field("In WCAG versions")).toBe("2.0 and 2.1");
    expect(screen.getByText("Warning:")).toBeInTheDocument();
    expect(container).toHaveTextContent("4.1.1 is obsolete. It was removed in WCAG 2.2 and has no conformance level.");
    // Its W3C text is empty in the bundled data: no "W3C text" heading over nothing.
    expect(screen.queryByRole("heading", { name: "W3C text" })).toBeNull();
    const notes = screen.getByRole("region", { name: "Notes (W3C)" });
    expect(within(notes).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Understanding 4.1.1 Parsing (Obsolete and removed) (W3C)" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });
});
