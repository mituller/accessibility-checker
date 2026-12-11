# Contract: Page structure and states (003)

What a visitor, a keyboard user and a screen reader get in each state. These are the expected results for the
end-to-end and accessibility tests (plan Test Plan, W- and E- cases).

## Always present

- `<html lang="en">`. The title follows research R7.
- **A skip link**, "Skip to results", first in tab order and visible on focus.
- **Landmarks**: `header` (site name), `main`, and `footer`. The footer links to the README, WCAG 2.2, and "Use
  it from an AI tool", which shows the MCP address and the `claude mcp add` command (FR-011).
- **One `h1`**: "Look up a WCAG success criterion".
- **A search form** (`role="search"`):
  - a visible `<label>` "Criterion number or name";
  - an `<input type="search">`, with a hint "For example 1.4.3, or Contrast (Minimum)" linked by
    `aria-describedby`;
  - a submit button, "Look up".
- **A results region**: `<section aria-labelledby>`, with an `h2` that is visually hidden until there's a result.
- **One polite live region**, which announces the outcome in a short sentence, such as "Found 1.4.3 Contrast
  (Minimum)", "3 criteria match contrast" or "No criterion matches 9.9.9". Focus is never moved by a result
  (FR-008). The full result is reachable by heading or the skip link.
- **A `<noscript>` message**: "This page needs JavaScript. You can also use the lookup from an AI tool at
  https://a11y.<domain>/mcp", with a link to the README.
- **Focus**: visible on every interactive element (2px outline, 3:1 contrast), and never hidden under sticky
  content (WCAG 2.4.11). Targets are at least 24 × 24 CSS pixels (2.5.8).

## By state

| State | Results region content | Live region says |
|---|---|---|
| `idle` | Short intro paragraph | Nothing |
| `working` (after 1 s) | "Working…" with a spinner, which stops when reduced motion is preferred | "Looking up <text>…" |
| `found` | `h2` "<number> <name>". A labeled-field list (`<dl>`): Level, Status "current", In WCAG versions, Source "W3C WCAG <version>". Then "W3C text": the text as paragraphs and lists (research R5), left out when the text is empty (4.1.1 in the bundled data). Then "Notes (W3C)", if any. Then "Defined terms (W3C)", if any, each a link. Then the link "Understanding <number> <name> (W3C)". Then a source line naming the WCAG data and its license | "Found <number> <name>" |
| `obsolete` | As `found`, but Level is "none (obsolete)", Status is "obsolete. Removed in WCAG 2.2", and there's a Warning status message saying the same in words | "Found <number> <name>, obsolete" |
| `multiple` | `h2` "<count> criteria match "<text>"". A list where each item is a link "<number> <name>, Level <level>" to `/?q=<number>` | "<count> criteria match <text>" |
| `not_found` | Warning status message with the tool's `message` | "No criterion matches <text>" |
| `input_error` | Nothing new in the results. The field gets `aria-invalid="true"`, and an Error status message under it is linked by `aria-describedby` and announced | The error text |
| `busy` | Warning: "The service is busy. Try again in a few seconds." with a Try again button | The warning text |
| `error` | Error: "The lookup service isn't responding." with a Try again button | The error text |

Status messages follow the data model's StatusMessage rules: a word label, an icon and a color, always all
three.

## Display rules

- **Reflow**: no horizontal scrolling at 320 CSS pixels wide or at 400% zoom. Long words and URLs wrap
  (SC-005).
- **Color schemes**: light and dark follow `prefers-color-scheme`. Every text meets 4.5:1 and every non-text
  indicator 3:1, in both schemes. Forced-colors (high contrast) mode keeps borders and focus outlines visible.
- **Motion**: `prefers-reduced-motion` stops the spinner and any transition.
- **Text spacing**: the layout survives the WCAG 1.4.12 text-spacing overrides without clipping.
