// T037: the scan form's labels, hint, selects and error (contracts/ui-states.md "Always present").
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { expectNoAxeViolations } from "@/test/axe";
import { DEFAULT_TARGET } from "@/scan/types";
import { ScanForm } from "./ScanForm";

function form(error: string | null = null) {
  const props = { onUrlChange: vi.fn(), onTargetChange: vi.fn(), onScan: vi.fn() };
  const view = render(<ScanForm url="" target={DEFAULT_TARGET} error={error} {...props} />);
  return { ...view, ...props };
}

describe("ScanForm", () => {
  it("labels every control and gives the address a hint", async () => {
    const { container } = form();
    const field = screen.getByRole("textbox", { name: "Web page address" });
    expect(field).toHaveAttribute("type", "url");
    expect(field).toHaveAttribute("inputmode", "url");
    expect(field).toHaveAttribute("autocomplete", "url");
    expect(field).toHaveAccessibleDescription("For example https://example.com");
    expect(screen.getByRole("search")).toContainElement(field);
    const version = screen.getByRole("combobox", { name: "WCAG version" });
    expect(version).toHaveValue("2.2");
    expect([...version.querySelectorAll("option")].map((o) => o.textContent)).toEqual(["2.2", "2.1", "2.0"]);
    const level = screen.getByRole("combobox", { name: "Level" });
    expect(level).toHaveValue("AA");
    expect([...level.querySelectorAll("option")].map((o) => o.textContent)).toEqual(["A and AA", "A only"]);
    expect(screen.getByRole("button", { name: "Scan" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("marks the field invalid and links the error", async () => {
    const { container } = form("Enter the address of a web page to scan, such as https://example.com.");
    const field = screen.getByRole("textbox", { name: "Web page address" });
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription(
      "For example https://example.com Error: Enter the address of a web page to scan, such as https://example.com.",
    );
    await expectNoAxeViolations(container);
  });

  it("reports changes and submits", async () => {
    const user = userEvent.setup();
    const { onUrlChange, onTargetChange, onScan } = form();
    await user.type(screen.getByRole("textbox", { name: "Web page address" }), "a");
    expect(onUrlChange).toHaveBeenCalledWith("a");
    await user.selectOptions(screen.getByRole("combobox", { name: "Level" }), "A only");
    expect(onTargetChange).toHaveBeenCalledWith({ wcag_version: "2.2", level: "A" });
    await user.selectOptions(screen.getByRole("combobox", { name: "WCAG version" }), "2.0");
    expect(onTargetChange).toHaveBeenCalledWith({ wcag_version: "2.0", level: "AA" });
    await user.click(screen.getByRole("button", { name: "Scan" }));
    expect(onScan).toHaveBeenCalledTimes(1);
  });
});
