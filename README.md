# a11y-audit

"a11y" is a common short form of "accessibility": the "a", 11 letters, then the "y". This is an MCP server that
helps people and AI agents find, understand and fix accessibility issues against the Web Content Accessibility
Guidelines (WCAG).

The first tool, `get_criterion`, looks up a WCAG 2.2 success criterion and returns the exact W3C wording,
its level, the WCAG versions that include it, and a link to the W3C explanation of the criterion.

## Requirements

- [uv](https://docs.astral.sh/uv/), which installs Python 3.12 if needed

## Run the server

Install the dependencies:

```bash
uv sync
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

All callers share one limit: 1 request a second, with bursts of up to 10. If several people use it at once,
for example during a demo, a request may briefly get "too many requests". Wait a few seconds and try again. The
hosted server logs each tool call's outcome and timing, but never the text you look up.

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
