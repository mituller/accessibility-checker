// The header matches tuller.dev's, and its toggle switches light and dark, remembers the choice, and otherwise
// follows the system setting.
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { APP_NAME, SITE_URL, SiteHeader } from "./SiteHeader";
import { expectNoAxeViolations } from "@/test/axe";
import { THEME_KEY } from "@/theme";

let systemDark = false;
const listeners = new Set<() => void>();

function setSystemDark(dark: boolean) {
  systemDark = dark;
  act(() => {
    for (const listener of listeners) listener();
  });
}

beforeEach(() => {
  systemDark = false;
  listeners.clear();
  localStorage.clear();
  document.documentElement.classList.remove("dark");
  vi.stubGlobal(
    "matchMedia",
    (query: string) =>
      ({
        get matches() {
          return systemDark;
        },
        media: query,
        addEventListener: (_type: string, listener: () => void) => listeners.add(listener),
        removeEventListener: (_type: string, listener: () => void) => listeners.delete(listener),
      }) as unknown as MediaQueryList,
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const toggle = () => screen.getByRole("button", { name: "Dark theme" });
const isDark = () => document.documentElement.classList.contains("dark");

describe("site header", () => {
  it("links back to tuller.dev and names the page", async () => {
    const { container } = render(<SiteHeader />);
    const home = screen.getByRole("link", { name: /Michael Tuller/ });
    expect(home).toHaveAttribute("href", SITE_URL);
    expect(screen.getByRole("banner")).toHaveTextContent(APP_NAME);
    await expectNoAxeViolations(container);
  });

  it("follows the system setting until the visitor chooses", () => {
    render(<SiteHeader />);
    expect(isDark()).toBe(false);
    expect(toggle()).toHaveAttribute("aria-pressed", "false");
    setSystemDark(true);
    expect(isDark()).toBe(true);
    expect(toggle()).toHaveAttribute("aria-pressed", "true");
  });

  it("switches theme, remembers the choice, and stops following the system", async () => {
    render(<SiteHeader />);
    const user = userEvent.setup();
    await user.click(toggle());
    expect(isDark()).toBe(true);
    expect(toggle()).toHaveAttribute("aria-pressed", "true");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
    setSystemDark(false);
    expect(isDark()).toBe(true);
    await user.click(toggle());
    expect(isDark()).toBe(false);
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
  });

  it("starts from a remembered choice", () => {
    localStorage.setItem(THEME_KEY, "dark");
    render(<SiteHeader />);
    expect(isDark()).toBe(true);
    expect(toggle()).toHaveAttribute("aria-pressed", "true");
  });
});
