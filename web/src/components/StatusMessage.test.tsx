// W-11 and W-10 for status messages: word label, decorative icon, no axe violations (FR-007).
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { expectNoAxeViolations } from "@/test/axe";
import { StatusMessage, type StatusKind } from "./StatusMessage";

describe("StatusMessage", () => {
  it.each<[StatusKind, string]>([
    ["error", "Error:"],
    ["warning", "Warning:"],
    ["success", "Success:"],
  ])("%s has the word label %s and a decorative icon", async (kind, label) => {
    const { container } = render(<StatusMessage kind={kind}>Something happened.</StatusMessage>);
    const message = container.querySelector('[data-slot="status-message"]');
    expect(message).not.toBeNull();
    expect(message).toHaveTextContent(`${label} Something happened.`);
    expect(screen.getByText(label).tagName).toBe("STRONG");
    const icon = message?.querySelector("svg");
    expect(icon).not.toBeNull();
    expect(icon).toHaveAttribute("aria-hidden", "true");
    expect(message).not.toHaveAttribute("role");
    await expectNoAxeViolations(container);
  });

  it("renders an action after the text", () => {
    render(
      <StatusMessage kind="warning" action={<button type="button">Try again</button>}>
        Busy.
      </StatusMessage>,
    );
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
