// T037, T039, T049: the page as a whole (contracts/ui-states.md; FR-019). Results come from real recorded scans.
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { EXAMPLE_PROMPT } from "./components/Footer";
import { INVALID_LEVEL, INVALID_VERSION } from "./scan/address";
import { BUSY_MESSAGE, ERROR_MESSAGE } from "./scan/announce";
import type { ScanOutcomeKind } from "./scan/client";
import { fixture } from "./scan/fixtures";
import messages from "./scan/messages.json";
import type { ScanFn } from "./scan/state";
import { expectNoAxeViolations } from "./test/axe";

function answering(...outcomes: ScanOutcomeKind[]) {
  const queue = [...outcomes];
  return vi.fn<ScanFn>(() => {
    const next = queue.shift();
    return next ? Promise.resolve(next) : new Promise<ScanOutcomeKind>(() => undefined);
  });
}

const respond = (name: string): ScanOutcomeKind => ({ kind: "response", response: fixture(name) });
const liveRegion = () => screen.getByRole("status");
const field = () => screen.getByRole("textbox", { name: "Web page address" });

async function scanFor(text: string) {
  const user = userEvent.setup();
  await user.clear(field());
  if (text !== "") await user.type(field(), text);
  await user.click(screen.getByRole("button", { name: "Scan" }));
  return user;
}

describe("idle page", () => {
  it("has the heading, form, about note, skip link, landmarks and footer", async () => {
    const { container } = render(<App scanFn={answering()} />);
    expect(screen.getByRole("heading", { level: 1, name: "Scan a web page for WCAG failures" })).toBeInTheDocument();
    expect(screen.getByRole("search")).toContainElement(field());
    expect(screen.getByRole("region", { name: "About these results" })).toHaveTextContent("axe-core 4.14.1");
    expect(screen.getByRole("link", { name: /W3C's guidance on evaluating accessibility/ })).toHaveAttribute(
      "href",
      "https://www.w3.org/WAI/test-evaluate/",
    );
    expect(screen.getByRole("link", { name: "Skip to results" })).toHaveAttribute("href", "#results");
    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("main")).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(screen.getByText(/claude mcp add --transport http a11y-audit http:\/\/localhost(:\d+)?\/mcp/)).toBeInTheDocument();
    const aiSection = screen.getByRole("region", { name: "Scan from an AI tool" });
    expect(aiSection).toHaveTextContent(EXAMPLE_PROMPT);
    expect(screen.getByRole("link", { name: "Scan from an AI tool" })).toHaveAttribute("href", "#use-from-ai-tool");
    expect(liveRegion()).toHaveTextContent("");
    expect(document.title).toBe("WCAG scanner");
    await expectNoAxeViolations(container);
  });
});

describe("scanning and results", () => {
  it("shows scanning, then the results, announcing both without moving focus", async () => {
    let finish: (outcome: ScanOutcomeKind) => void = () => undefined;
    const scanFn = vi.fn<ScanFn>(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const { container } = render(<App scanFn={scanFn} />);
    await scanFor("shop.example/lang-and-ids/index.html");
    expect(scanFn).toHaveBeenCalledWith(
      { url: "shop.example/lang-and-ids/index.html", target: { wcag_version: "2.2", level: "AA" } },
      expect.anything(),
    );
    expect(screen.getByText(/Scanning shop\.example\/lang-and-ids\/index\.html… This can take up to 25 seconds\./)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Results" })).toHaveAttribute("aria-busy", "true");
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent("Scanning shop.example/lang-and-ids/index.html");
    });
    await expectNoAxeViolations(container);
    act(() => {
      finish(respond("results"));
    });
    expect(await screen.findByRole("heading", { level: 3, name: "Failures" })).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent(`Scan finished: ${fixture("results").summary?.text ?? ""}`);
    });
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Scan" }));
    expect(window.location.search).toBe("?url=shop.example%2Flang-and-ids%2Findex.html&version=2.2&level=AA");
    expect(document.title).toBe("Scan of shop.example – WCAG scanner");
    await expectNoAxeViolations(container);
  });

  it("announces the no-failures sentence", async () => {
    const { container } = render(<App scanFn={answering(respond("no-failures"))} />);
    await scanFor("shop.example");
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent("No automated failures found. This doesn't mean the page meets WCAG.");
    });
    await expectNoAxeViolations(container);
  });
});

describe("problems", () => {
  it("refuses an empty address without sending anything", async () => {
    const scanFn = answering();
    const { container } = render(<App scanFn={scanFn} />);
    await scanFor("");
    expect(scanFn).not.toHaveBeenCalled();
    expect(field()).toHaveAttribute("aria-invalid", "true");
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent(`Error: ${messages.empty}`);
    });
    await expectNoAxeViolations(container);
  });

  it.each([
    ["refused-address-not-allowed", "Warning:"],
    ["refused-invalid-address", "Warning:"],
    ["failed-unreachable", "Error:"],
    ["failed-not-html", "Error:"],
  ])("shows %s with its status word", async (name, word) => {
    const { container } = render(<App scanFn={answering(respond(name))} />);
    await scanFor("x.example");
    const message = fixture(name).message;
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.getByText(word)).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent(`${word} ${message}`);
    });
    await expectNoAxeViolations(container);
  });

  it("shows busy with Try again, which re-runs the scan", async () => {
    const scanFn = answering({ kind: "busy" }, respond("no-failures"));
    const { container } = render(<App scanFn={scanFn} />);
    const user = await scanFor("shop.example");
    expect(await screen.findByText(BUSY_MESSAGE)).toBeInTheDocument();
    await expectNoAxeViolations(container);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(scanFn).toHaveBeenCalledTimes(2);
    expect(await screen.findByText(/This doesn't mean the page meets WCAG\./, { selector: "p" })).toBeInTheDocument();
  });

  it("shows the tool's own busy message when the day's limit is reached", async () => {
    const daily =
      "The scanner has used today's 100 scans: it's a demo, with a daily limit for everyone. " +
      "Try again tomorrow; the count resets at midnight UTC.";
    const { container } = render(<App scanFn={answering({ kind: "busy", message: daily })} />);
    await scanFor("shop.example");
    expect(await screen.findByText(daily)).toBeInTheDocument();
    expect(screen.queryByText(BUSY_MESSAGE)).not.toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegion()).toHaveTextContent(`Warning: ${daily}`);
    });
    await expectNoAxeViolations(container);
  });

  it("shows the service error with Try again", async () => {
    const { container } = render(<App scanFn={answering({ kind: "error", reason: "timeout" })} />);
    await scanFor("shop.example");
    expect(await screen.findByText(ERROR_MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });
});

describe("target and address", () => {
  it("sends the chosen version and level and keeps them in the address", async () => {
    const scanFn = answering(respond("results-level-a"));
    render(<App scanFn={scanFn} />);
    const user = userEvent.setup();
    await user.selectOptions(screen.getByRole("combobox", { name: "WCAG version" }), "2.1");
    await user.selectOptions(screen.getByRole("combobox", { name: "Level" }), "A only");
    await scanFor("shop.example");
    expect(scanFn).toHaveBeenCalledWith({ url: "shop.example", target: { wcag_version: "2.1", level: "A" } }, expect.anything());
    expect(window.location.search).toBe("?url=shop.example&version=2.1&level=A");
  });

  it("scans the address on load", async () => {
    window.history.replaceState(null, "", "/?url=https%3A%2F%2Fshop.example%2F&version=2.0&level=A");
    const scanFn = answering(respond("results-many"));
    render(<App scanFn={scanFn} />);
    await waitFor(() => {
      expect(scanFn).toHaveBeenCalledWith(
        { url: "https://shop.example/", target: { wcag_version: "2.0", level: "A" } },
        expect.anything(),
      );
    });
    expect(field()).toHaveValue("https://shop.example/");
    expect(screen.getByRole("combobox", { name: "WCAG version" })).toHaveValue("2.0");
    expect(screen.getByRole("combobox", { name: "Level" })).toHaveValue("A");
  });

  it.each([
    ["version=3.0", INVALID_VERSION],
    ["level=AAA", INVALID_LEVEL],
  ])("refuses an invalid %s in the address without scanning", async (param, message) => {
    window.history.replaceState(null, "", `/?url=shop.example&${param}`);
    const scanFn = answering();
    render(<App scanFn={scanFn} />);
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(scanFn).not.toHaveBeenCalled();
    expect(field()).toHaveAttribute("aria-invalid", "true");
  });

  it("rescans on back and forward", async () => {
    const scanFn = answering(respond("results"), respond("no-failures"), respond("results"));
    render(<App scanFn={scanFn} />);
    await scanFor("first.example");
    await scanFor("second.example");
    expect(scanFn).toHaveBeenCalledTimes(2);
    act(() => {
      window.history.back();
    });
    await waitFor(() => {
      expect(scanFn).toHaveBeenCalledTimes(3);
    });
    expect(scanFn.mock.calls[2]?.[0].url).toBe("first.example");
    expect(field()).toHaveValue("first.example");
  });

  it("doesn't rescan when only the fragment changes, as the skip link does", async () => {
    const scanFn = answering(respond("results"), respond("no-failures"));
    render(<App scanFn={scanFn} />);
    await scanFor("shop.example");
    expect(await screen.findByRole("heading", { level: 3, name: "Failures" })).toBeInTheDocument();
    act(() => {
      window.history.pushState(null, "", `${window.location.pathname}${window.location.search}#results`);
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(scanFn).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("heading", { level: 3, name: "Failures" })).toBeInTheDocument();
  });
});
