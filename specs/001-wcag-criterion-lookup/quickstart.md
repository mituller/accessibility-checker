# Quickstart: WCAG Success Criterion Lookup

**Feature**: [spec.md](spec.md) | **Contract**: [contracts/get_criterion.md](contracts/get_criterion.md)

How to check the feature works end to end. This is also the demo script (spec Scope Check).

## Prerequisites

- `uv` installed (it fetches Python 3.12 if needed)
- An MCP client for the manual demo: MCP Inspector (`npx @modelcontextprotocol/inspector`) or Claude Code

## Set up

```bash
uv sync
```

## Automated checks (same order as CI)

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest
```

Expected: all pass. `pytest` covers the data-layer tests (counts, hierarchy, hash), the converter's word-for-word
check for all 87 criteria, matching rules, and the contract tests for `get_criterion` through an in-memory MCP client.

## Run the server

```bash
uv run a11y-audit                      # stdio, for local MCP clients
uv run a11y-audit --transport http     # Streamable HTTP on http://127.0.0.1:8000/mcp
```

Expected: the server starts in under 2 seconds and logs one JSON line with the WCAG version and data hash.
If `wcag.json` does not match the hash in `manifest.json`, it exits with an error naming both hashes.

## Demo scenarios

Call `get_criterion` with each `query` and check the result.

| # | `query` | Expected outcome | Check |
|---|---|---|---|
| 1 | `1.4.3` | found | Level AA; versions 2.0, 2.1, 2.2; list items Large Text, Incidental, Logotypes; Understanding link to `contrast-minimum.html` |
| 2 | `focus visible` | found | Same result as `2.4.7` |
| 3 | `1.4.1` | found | One note under "Notes (informative)", not in the main text |
| 4 | `1.1.1` | found | "Defined terms" includes non-text content and text alternative, each with a W3C link; no link markup in the text |
| 5 | `2.4.11` | found | Versions: 2.2 only |
| 6 | `contrast` | multiple_matches | 1.4.3, 1.4.6, 1.4.11, in that order; no criterion text |
| 7 | `4.1.1` | found | Status obsolete; no level; versions 2.0, 2.1 |
| 8 | `9.9.9` | not_found | Message repeats "9.9.9" and gives example inputs |
| 9 | `1.4` | not_found | Message says only success criteria can be looked up |
| 10 | `   ` | tool error | Message asks for a number or name |

Every successful result names WCAG 2.2 and includes the source link.

## Accessibility check

Read the text output for scenarios 1, 6 and 7 with a screen reader (VoiceOver: Cmd+F5) or as plain text. Level,
status and outcome must be understandable from words alone, and headings must separate W3C text from server labels.
