# Contract: scanner page states

**Feature**: [spec.md](../spec.md) | States: [data-model.md PageState](../data-model.md#pagestate-web)

## Always present

- Skip link "Skip to results", header, `main` with the `h1` "Scan a web page for WCAG failures", footer.
- A search form (`role="search"`) with:
  - "Web page address" text field (`type="url"`, `inputmode="url"`, `autocomplete="url"`), hint "For example
    https://example.com";
  - "WCAG version" select (2.2, 2.1, 2.0) and "Level" select ("A and AA", "A only");
  - a "Scan" button.
- A short "About these results" note: checks are made by axe-core 4.14.1, automated checks find only some
  problems, and a link to the W3C's guidance on evaluation (FR-016).
- One polite live region for announcements. Results never move focus.

## States

| State | Results region shows | Announced |
|---|---|---|
| `idle` | Introduction | — |
| `scanning` | "Scanning <address>… This can take up to 25 seconds." with a spinner (`aria-hidden`; still when reduced motion is on) | "Scanning <address>" |
| `results` | `h2` "Results for <final address>", target, time; summary sentence; `h3` sections in order: Failures, Needs human review, No automated failures found, Not tested automatically, Obsolete (2.0/2.1 only), Best practices (not WCAG requirements). Each failed or review criterion is an `h4` "<number> <name> (Level <level>)", outcome in words, Understanding link, and a list of findings: locator, excerpt in `<code>`, what was wrong, determination and impact in words, rule help link. "And N more" when cut. The "No automated failures found" and "Not tested automatically" sections are lists of criterion links | "Scan finished: <summary text>" |
| `no_failures` | As `results`, with the summary first: "No automated failures found. This doesn't mean the page meets WCAG." | Same sentence |
| `input_error` | Field marked `aria-invalid`, error under it linked by `aria-describedby`; nothing sent | The error |
| `refused` | Warning: the server's message | The message |
| `failed` | Error: the server's message, with "Try again" | The message |
| `busy` | Warning: the tool's message, with "Try again". From a 429 or the minute's limit: "The scanner is busy: it allows 10 scans a minute for everyone. Try again in a few seconds." From the day's limit (FR-014a), the daily message in contracts/scan_page.md | The message |
| `error` | Error: "The scan service isn't responding. Try again in a minute." with "Try again" | The message |

Status words always appear with their color and icon (Warning:, Error:), as in 003's StatusMessage.

## Address and history

Starting a scan pushes `/?url=…&version=…&level=…`; opening it fills the form and scans; back and forward rescan.
Title: "Scan of <host> – WCAG scanner", "WCAG scanner" when idle.

## Display rules

As feature 003: WCAG 2.2 AA in light and dark, forced colors, reduced motion, 320 px reflow, text spacing, focus
always visible, no cookies or storage, a `<noscript>` message pointing to the MCP server.

## Test IDs

- **W-01…** Vitest: each component and state, axe clean.
- **E-01** every state axe clean with WCAG 2.0–2.2 A/AA tags, no console errors or CSP violations, in Chromium,
  Firefox, WebKit and Edge (`/mcp` mocked from recorded fixture results).
- **E-02** keyboard: scan, move through results, open a link, Try again.
- **E-03** 320 px and text spacing for each state.
- **E-04** history: `/?url=` opens a scan; back and forward.
- **E-05** one real scan of a local fixture page (dev-only loopback flag).
- **E-06** live check for the deploy: scan the page's own address.
