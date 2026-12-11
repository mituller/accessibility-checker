# a11y-audit

"a11y" is a common short form of "accessibility": the "a", 11 letters, then the "y". This is an MCP server that
helps people and AI agents find, understand and fix accessibility issues against the Web Content Accessibility
Guidelines (WCAG).

It has two tools:

- `scan_page` loads one web page in a headless browser, checks it with
  [axe-core](https://github.com/dequelabs/axe-core), and lists what fails WCAG 2.0, 2.1 or 2.2 at level A or AA,
  criterion by criterion. A web page at the server's address runs the same scan.
- `get_criterion` looks up a WCAG 2.2 success criterion and returns the exact W3C wording, its level, the WCAG
  versions that include it, and a link to the W3C explanation of the criterion.

## Scan a page

Open the hosted page at `https://a11y.<domain>/`, enter a web page address, and choose Scan. You can choose the
WCAG version (2.2, 2.1 or 2.0) and the level (A and AA, or A only). The results list:

- failures, by success criterion, with each failing element, its markup and what was wrong
- items that need human review, criteria with no automated failures, and criteria automated checks can't test
- best-practice failures, in their own section, because they aren't WCAG requirements

The address of the results page, `https://a11y.<domain>/?url=…&version=…&level=…`, runs the same scan again when
you open or share it.

Automated checks find only some problems. A page with no automated failures can still fail WCAG, and some criteria
can only be checked by a person.

Limits:

- One page per scan: links aren't followed. Frames from other sites aren't scanned, and the results say so.
- Public addresses only, over http or https on the usual ports. Private, loopback and cloud metadata addresses are
  refused, including after redirects.
- At most 5 redirects, 10 MB loaded and about 25 seconds per scan.
- Everyone shares 10 scans a minute and 100 scans a day. When the minute's scans are used up, the page says the
  scanner is busy; try again in a minute. When the day's are used up, try again after midnight UTC.
- The hosted server logs each scan's outcome, timing, host name and counts, never the page's path, query, title or
  content.

## Scan from an AI tool

`scan_page` is an MCP tool on the same server, with the same limits. Add the server to Claude Code:

```bash
claude mcp add --transport http a11y-audit https://a11y.<domain>/mcp
```

Then ask, for example:

> Use a11y-audit to scan https://example.com for WCAG 2.2 AA failures, then explain how to fix each one.

The tool and the page give the same findings for the same address and target.

## Requirements

- [uv](https://docs.astral.sh/uv/), which installs Python 3.12 if needed
- [Node.js](https://nodejs.org/) 22 or later, only to build the scan page

## Run the server

Install the dependencies, and the headless Chromium that `scan_page` uses:

```bash
uv sync
uv run playwright install --only-shell chromium
```

To serve the scan page at `http://127.0.0.1:8000/` as well, build it first:

```bash
(cd web && npm ci && npm run build)
```

Run over standard input and output, for MCP clients on the same computer:

```bash
uv run a11y-audit
```

Run over Streamable HTTP, at `http://127.0.0.1:8000/mcp`:

```bash
uv run a11y-audit --transport http
```

To add the server to Claude Code from this folder:

```bash
claude mcp add a11y-audit -- uv run --directory "$(pwd)" a11y-audit
```

## Use the hosted server

The server also runs on AWS Lambda at an address of the form `https://a11y.<domain>/mcp`, over Streamable HTTP.
It needs no sign-in and no installation. To add it to Claude Code:

```bash
claude mcp add --transport http a11y-audit https://a11y.<domain>/mcp
```

All callers share one limit: 1 request a second, with bursts of up to 10, and scans are limited further to
10 a minute. If several people use it at once,
for example during a demo, a request may briefly get "too many requests". Wait a few seconds and try again. The
hosted server logs each tool call's outcome and timing, but never the text you look up, or a scanned page's path, query or content.

To run your own copy, see [the deployment runbook](docs/deploy.md).

## The `get_criterion` tool

`get_criterion` takes one input, `query`, of 1 to 200 characters. The query can be:

- a success criterion number, such as `1.4.3` or `SC 1.4.3`
- a name or part of a name, in any letter case, such as `Contrast (Minimum)` or `focus visible`
- a W3C identifier, such as `contrast-minimum`

Every answer comes back twice: as structured fields for agents, and as plain text with headings and labeled
fields for people and screen readers. Each answer says in words which of these outcomes it is:

| Outcome | When | What you get |
|---|---|---|
| Found | The query matches one criterion | Number, name, level, status, WCAG versions, the W3C text, any informative notes, the glossary terms the text links to, and the link to the criterion's Understanding page |
| Several matches | Part of a name matches more than one criterion, such as `contrast` | A list of the matching criteria with number, name and level, to choose from |
| Not found | Nothing matches | What you searched for and examples of what to enter |

An empty query, or one longer than 200 characters, returns an error that explains what to enter.

Success criterion 4.1.1 Parsing is returned with the status "obsolete" and no level, because it was removed in
WCAG 2.2.

## Where the WCAG text comes from

The W3C text is taken unchanged from the
[WCAG 2.2 data published by W3C](https://www.w3.org/WAI/WCAG22/wcag.json), downloaded on 2026-12-09 and bundled
with the server. Only formatting is changed: HTML becomes plain text, and links keep their words.
Every answer names the WCAG version and links to the W3C source.

The bundled file is checked against the SHA-256 hash in `src/a11y_audit/data/wcag/manifest.json` when the server
starts. If they do not match, the server does not start.

WCAG content is copyright World Wide Web Consortium and is used under the
[W3C Document License](https://www.w3.org/copyright/document-license-2023/).

## Development

Run the same checks as CI, in the same order:

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

Before a release, check that all Understanding links still work. This needs a network connection, so CI does
not run it:

```bash
uv run python scripts/check_understanding_links.py
```

Design documents for each feature are in `specs/`, and architecture decisions are in `docs/adr/`.
