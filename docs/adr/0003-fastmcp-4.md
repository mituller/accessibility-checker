# ADR-0003: Use FastMCP 4.x

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Constitution v1.0.0 pinned FastMCP 3.x below 4.0 and required an ADR and a passing contract-test suite to move to 4.x.
No server code exists yet, so this is a choice of starting version, not a migration.

On 2026-12-09:

| Line | Latest | First release | Status |
|---|---|---|---|
| 4.x | 4.2.8 (2026-12-09) | 4.0.0 (2026-08-31) | Current stable, released for over three months |
| 3.x | 3.4.13 (2026-12-04) | 3.0.0 | Older line, still receiving fixes |

A smoke test against 4.2.8 confirmed that the features the first tool needs work: the in-memory `Client`, middleware
(`on_call_tool`), structured output with an output schema, `ToolResult`, `ToolError` returned as `isError`, and tool
annotations. FastMCP 4 is built on MCP Python SDK v2, which renames some fields to snake_case (for example
`output_schema` instead of `outputSchema`).

## Decision

Use FastMCP 4.x, pinned `fastmcp>=4.2,<5.0`, with exact versions locked in `uv.lock`. Constitution v1.1.0 updates the
Technology Constraints to match. Moving to 5.x will need its own ADR and a passing contract-test suite.

## Consequences

- **Good:** we start on the line that gets new features and fixes, with no 3→4 migration later.
- **Good:** examples and docs at gofastmcp.com describe 4.x.
- **Bad:** 4.2.8 was released the same day as this decision. The lockfile pins it exactly, so upgrades happen on purpose,
  with the contract tests as the check.
- **Bad:** some older community examples use 3.x or SDK v1 field names and need adjusting.
- **Condition:** the contract tests from feature 001 (`get_criterion`) are the suite the constitution asks for. They must
  pass on 4.x before feature 001 is done.

## Verification

- 2026-12-09: the contract tests for `get_criterion` (feature 001) pass on FastMCP 4.2.8, the version locked in `uv.lock`. This meets the condition above.
