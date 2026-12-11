// Several matches (US2, FR-004; contracts/ui-states.md "multiple"; W-10).
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { fixtures } from "@/lookup/fixtures";
import { expectNoAxeViolations } from "@/test/axe";
import { MatchList } from "./MatchList";

describe("MatchList", () => {
  it("says how many match, and lists each as a link, sorted by number", async () => {
    const { container } = render(<MatchList response={fixtures["multiple-contrast"]} />);
    expect(screen.getByRole("heading", { level: 2, name: "3 criteria match “contrast”" })).toBeInTheDocument();
    const links = within(screen.getByRole("list")).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "1.4.3 Contrast (Minimum), Level AA",
      "1.4.6 Contrast (Enhanced), Level AAA",
      "1.4.11 Non-text Contrast, Level AA",
    ]);
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/?q=1.4.3", "/?q=1.4.6", "/?q=1.4.11"]);
    expect(container).not.toHaveTextContent("The visual presentation");
    await expectNoAxeViolations(container);
  });

  it("chooses a match in place when a handler is given", async () => {
    const onChoose = vi.fn();
    render(<MatchList response={fixtures["multiple-contrast"]} onChoose={onChoose} />);
    await userEvent.click(screen.getByRole("link", { name: "1.4.6 Contrast (Enhanced), Level AAA" }));
    expect(onChoose).toHaveBeenCalledWith("1.4.6");
  });
});
