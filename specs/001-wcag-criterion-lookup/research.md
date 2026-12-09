# Research: WCAG Success Criterion Lookup

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-09

Each entry records a decision, why it was chosen, and what else was considered.

## R1. FastMCP version

- **Decision**: Pin `fastmcp>=4.2,<5.0` (4.2.8 is the latest stable release on 2026-12-09), locked exactly in `uv.lock`.
  Recorded in [ADR-0003](../../docs/adr/0003-fastmcp-4.md); constitution amended to v1.1.0 to match.
- **Rationale**: The user asked for the latest stable version. The 4.x line has been out since 2026-08-31. A smoke test
  on 4.2.8 confirmed everything this feature uses: in-memory `Client`, `Middleware.on_call_tool`, Pydantic return
  types producing an output schema, `ToolResult` with text and structured content, `ToolError` returned as
  `isError`, and tool annotations.
- **Watch for**: FastMCP 4 uses MCP Python SDK v2, which renames fields to snake_case (`output_schema`, not
  `outputSchema`). Code and tests use the new names.
- **Alternatives considered**: FastMCP 3.4.x, the original constitution pin. Rejected: it would mean a 3→4 migration
  later with no benefit now.

## R2. Python version and tooling

- **Decision**: Python 3.12 managed by `uv` (`requires-python = ">=3.12"`, `.python-version` = `3.12`).
  Type checker: `pyright` in strict mode for `src/`. Tests: `pytest` with `anyio` (bundled with FastMCP's
  dependencies) for async client tests.
- **Rationale**: The constitution sets the language and `uv`. The machine has Python 3.11 installed; `uv` fetches 3.12
  automatically, so no manual setup is needed. Pyright is fast and needs no plugins.
- **Alternatives considered**: `mypy`, also allowed by the constitution. Pyright chosen for speed and stricter defaults.
  `pytest-asyncio` instead of `anyio`. Rejected to avoid an extra dependency.

## R3. Where the WCAG data lives and how it is loaded

- **Decision**: Move `data/wcag/wcag.json` into the package at `src/a11y_audit/data/wcag/wcag.json`, next to a new
  `manifest.json`. Load it once at server start through `importlib.resources`, verify its SHA-256 against the
  manifest, convert all 87 criteria, and keep them in an in-memory index. If the hash does not match, the server
  does not start.
- **Rationale**: Package data ships inside the wheel and the container image with no path setup, and loading at
  startup keeps each lookup to a dictionary read (FR-008, SC-005). 87 criteria take well under 100 ms to convert,
  which matters for Lambda cold starts (ADR-0001). Failing on a hash mismatch prevents silently serving data that
  has not been reviewed (Principle II).
- **Alternatives considered**: Keep the file at the repo root and pass its path in a setting. Rejected: paths
  break between local runs, tests and the container. Convert to text at build time and bundle the result.
  Rejected for now: one more build step, and the conversion is cheap at startup.

## R4. Data manifest contents

- **Decision**: `manifest.json` holds `source_url`, `retrieved` (ISO date), `sha256`, `wcag_version` ("2.2") and
  `license_url` (W3C document license).
  - `source_url`: `https://www.w3.org/WAI/WCAG22/wcag.json`
  - `retrieved`: `2026-12-09` (the file's modification date in this repository)
  - `sha256`: `cc65737864c240abff66b005194c49918258d8baf686e342ca57096b61f2d460`
- **Rationale**: Principle II requires source URL, retrieval date and SHA-256. The WCAG version is what responses
  name.
- **Status**: Confirmed by the user on 2026-12-09: the file was downloaded from `https://www.w3.org/WAI/WCAG22/wcag.json`
  on 2026-12-09.

## R5. Converting W3C HTML to plain text without changing words

The criterion `content` field is HTML. Across all 87 criteria it uses only these tags: `p`, `div`, `dl`/`dt`/`dd`,
`ul`/`li`, `a`, `span`, `abbr`, `code`, `cite`, `em`. Notes are `<div class="note">` (46 in total, across 29
criteria), each with a `note-title` heading that reads "Note" (16) or "Note 1" to "Note 4" (30). Of the 275 links, 261 point to glossary
definitions (`#dfn-…`), 13 to other parts of WCAG 2.2, and 1 to the HTML specification.

- **Decision**: A small converter built on the standard library's `html.parser`:
  - `p` → a paragraph; whitespace inside it collapsed to single spaces.
  - `dl` → one list item per `dt`/`dd` pair: `- <dt text>: <dd text>`.
  - `ul`/`li` → `- <item text>`.
  - `a` → its words only. If `href` contains `#dfn-`, add `{term, url}` to the defined terms, once per URL, in
    order of first appearance. The term is the link's words as they appear in the text.
  - `abbr`, `code`, `cite`, `em`, `span` → their words only.
  - `div.note` → taken out of the main text. Each note becomes one entry in `notes`, without its heading. The numbers in "Note 1", "Note 2" are implied by the order of `notes`.
- **Rationale**: These rules change only formatting (Principle II), keep no link markup in the text (clarification 2),
  and add no dependency (Principle VIII). The separator `- ` and `: ` are punctuation, not words.
- **Verification rule** (used by tests, SC-001): Strip all tags from the source HTML, drop the note headings ("Note", "Note N"), and
  split into words. The words of `text` plus `notes` must equal that list exactly, in order.
- **Alternatives considered**: BeautifulSoup or `markdownify`. Rejected: an extra dependency for 10 tag types.
  Use the `details` field of the JSON. Rejected: it holds only the list items, not the main text or notes.

## R6. Name and number matching

- **Decision**: Normalize input by trimming, casefolding, removing a leading `sc` with optional space, then:
  1. If it looks like a number (`^\d+(\.\d+)*$`): exact match on criterion number. A one- or two-part number
     (principle or guideline) → not found, with a message saying only success criteria can be looked up.
  2. Exact match on the W3C short identifier (`id`, for example `non-text-content`) or any `alt_id`.
  3. Exact match on the full normalized name (lowercase, non-letters and non-digits replaced by spaces, spaces
     collapsed). "keyboard" finds 2.1.1 Keyboard, not 2.1.3 Keyboard (No Exception).
  4. Exact match on the normalized name with its parenthesized part removed, used only when it identifies exactly
     one criterion ("Parsing" finds "Parsing (Obsolete and removed)"). If it matches several, go on to step 5, so
     "contrast" lists all three contrast criteria, not only the two named "Contrast (…)".
  5. The normalized input appears inside one or more normalized names.
  Steps run in order; the first step with any match decides the result (except step 4, as described). One match → found; several → multiple
  matches, sorted by number; none → not found.
- **Rationale**: Exact matches win over partial ones (FR-003). Checked against the data: "contrast" matches 1.4.3,
  1.4.6 and 1.4.11; "reflow" and "focus visible" each match one; all 87 names are unique.
- **Alternatives considered**: Fuzzy matching (edit distance). Out of scope in the spec. Matching words in any order.
  Rejected: adds ambiguity with no example in the spec that needs it.

## R7. Tool interface and response shape

- **Decision**: One tool, `get_criterion`, with one input field `query` (a string; 1 to 200 characters after trimming, checked by the domain, not the schema,
  so the error can explain the limit as FR-009 requires). It returns both:
  - **Structured content** with an output schema (see [contracts/get_criterion.md](contracts/get_criterion.md)), so
    agents can read fields reliably.
  - **A text rendering** in Markdown, with a heading and labeled fields (`Level: AA`, `Status: current`), for clients
    and people that read text (Principle I).

  "Found", "multiple matches" and "not found" are normal results with an `outcome` field and a `message` in words.
  Input that is empty after trimming, or longer than 200 characters, is a tool error with an explanation.
- **Rationale**: A search that finds nothing is useful information for the agent, not a failure, so it should not
  look like an error. Bad input is the caller's mistake and is reported as an error (spec User Story 3).
- **Alternatives considered**: Separate `number` and `name` inputs. Rejected: the spec has one input, and the agent
  would have to guess which field to use. Text only. Rejected: agents parse fields more reliably than prose.

## R8. Source links

- **Decision**: `https://www.w3.org/WAI/WCAG22/Understanding/<id>.html`, where `<id>` is the criterion's short identifier
  (for example `.../Understanding/contrast-minimum.html`). Defined-term links keep the W3C URL from the source
  (`https://www.w3.org/TR/WCAG22/#dfn-…`).
- **Rationale**: Principle II requires a link to the Understanding page. The short identifiers in the data match
  W3C's Understanding file names, including `parsing.html` for the obsolete 4.1.1.
- **Verification**: A test checks every generated URL follows the pattern; an optional, non-CI check requests all 87
  URLs and expects status 200.

## R9. Logging and metrics

- **Decision**: FastMCP middleware in `server/` that, for every tool call, writes one JSON log line with
  `request_id`, `tool`, `outcome`, `latency_ms` and `error` (if any), using CloudWatch Embedded Metric Format so
  that when deployed, CloudWatch turns the same line into `Latency` and `Errors` metrics with no extra service.
  The `query` text is not logged.
- **Rationale**: Principle VII requires structured logs and per-tool metrics. Embedded Metric Format needs no SDK and
  works locally as plain JSON. Leaving out `query` keeps user input out of logs by default.
- **Alternatives considered**: OpenTelemetry. Rejected for now: a collector is more than this feature needs.

## R10. Scope of this feature's delivery

- **Decision**: This feature delivers the project setup (package, lockfile, lint, type check, tests, CI) and the
  lookup tool, runnable locally over stdio and Streamable HTTP. AWS infrastructure (CDK app, Lambda, budget alarm)
  is a separate, later feature.
- **Rationale**: Principle IV: each feature must be small enough to ship and demo on its own. The lookup can be
  demoed locally. Combining it with the first deployment would double the size of this feature.
- **Consequence**: The `cdk synth` step in CI and the budget alarm (Principle VII) start with the deployment feature.
  Until then, CI runs lint → type check → tests.
