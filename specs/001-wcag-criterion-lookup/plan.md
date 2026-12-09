# Implementation Plan: WCAG Success Criterion Lookup

**Branch**: `001-wcag-criterion-lookup` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-wcag-criterion-lookup/spec.md`

**Constitution**: `.specify/memory/constitution.md` v1.1.0

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Add the server's first MCP tool, `get_criterion`. It takes one text query (number, name, part of a name, or W3C
identifier) and returns a WCAG 2.2 success criterion's exact W3C wording, level, versions, informative notes,
linked glossary terms and Understanding page link, or a list of matches, or a clear "not found".

The bundled `wcag.json` moves into the package with a manifest (source, date, SHA-256). At startup the server checks
the hash, converts the W3C HTML to plain text with a small standard-library converter that changes formatting only,
and builds an in-memory index. Domain code is plain Python; FastMCP 4.x is a thin wrapper that adds the output
schema, a Markdown text rendering, and logging and metrics middleware. This feature also sets up the project
(package, lockfile, lint, type check, tests, CI). AWS deployment is a separate later feature ([research R10](research.md#r10-scope-of-this-features-delivery)).

## Technical Context

**Language/Version**: Python 3.12+, managed with `uv` (dependencies pinned in `uv.lock`)

**Primary Dependencies**: FastMCP `>=4.2,<5.0` (runtime; ADR-0003). Dev: `pytest`, `ruff`, `pyright`. HTML conversion uses the
standard library (`html.parser`), no extra dependency

**MCP Transport**: Streamable HTTP (hosted) and stdio (local)

**Standards Data**: Bundled W3C WCAG 2.2 JSON at `src/a11y_audit/data/wcag/wcag.json`, with `manifest.json`
(source URL, retrieval date, SHA-256); never fetched at request time

**Storage**: N/A. In-memory index built at startup

**Testing**: `pytest`: data-layer tests, converter word-for-word tests for all 87 criteria, matching tests, contract
tests through FastMCP's in-memory client. No evaluation set (no model output)

**Quality Gates**: `ruff` (lint, format), `pyright` (strict for `src/`), `pytest`. `cdk synth` starts with the
deployment feature

**Target Platform**: Local (stdio and HTTP) for this feature; AWS Lambda per ADR-0001 in the deployment feature

**Project Type**: MCP server (web service + library)

**WCAG Target**: All criteria in WCAG 2.2 data (versions 2.0, 2.1, 2.2; levels A, AA, AAA; plus obsolete 4.1.1)

**Model Output**: No

**Performance Goals**: Lookup under 10 ms in-process; under 1 s end to end (SC-005); data load under 200 ms at startup

**Constraints**: Query length 1 to 200 characters; no network access at request time; read-only

**Scale/Scope**: 87 criteria, 101 glossary terms in the data (terms not served in this feature); demo-level traffic

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked before research and again after design. Result: pass, with one exception (WF, `cdk synth`), justified in Complexity Tracking.

| # | Principle | How this plan complies | Status |
|---|-----------|------------------------|--------|
| I | Accessible by Default | Text content is Markdown with headings and labeled fields; level, status and outcome in words ([contract](contracts/get_criterion.md#text-content-rendering-of-the-same-result)); no link markup inside W3C text; error messages say what to enter. README section for the tool checked against WCAG 2.2 AA (quickstart accessibility check) | Pass |
| II | Source Fidelity and Attribution | Converter changes formatting only, verified word for word against stripped source HTML for all 87 criteria ([R5](research.md#r5-converting-w3c-html-to-plain-text-without-changing-words)); every result names WCAG 2.2 and links the Understanding page; server labels are separate from W3C text; `manifest.json` with SHA-256 checked at startup ([R3](research.md#r3-where-the-wcag-data-lives-and-how-it-is-loaded), [R4](research.md#r4-data-manifest-contents)) | Pass |
| III | Honest Results | 4.1.1 returned with status "obsolete" and no level. No findings or conformance claims (lookup only) | Pass |
| IV | Spec-Driven, Small Features | Specify and clarify done; analyze runs before implement. One tool, demoable locally; deployment split into its own feature ([R10](research.md#r10-scope-of-this-features-delivery)). ADR-0003 (FastMCP 4.x) written for this plan | Pass |
| V | Tested and Measured | Contract tests for input schema, output schema and errors via in-memory client; data-layer tests for counts, hierarchy and hash. The criterion-to-axe-tag mapping doesn't exist yet and gets its tests with the audit feature. No model output, so no eval set. Tests written first in tasks | Pass |
| VI | Secure and Least Privilege | Tool is read-only (`readOnlyHint`), fetches no URLs, stores nothing. No cloud resources, secrets or IAM in this feature | Pass |
| VII | Cost-Aware and Observable | JSON logs with request ID, tool name, outcome and latency, without the query text; Embedded Metric Format gives latency and error metrics once deployed ([R9](research.md#r9-logging-and-metrics)). Budget alarm arrives with the deployment feature, which is the first to create costs | Pass |
| VIII | Simplicity and Portability | No database or new service; standard-library HTML parser; `domain/` has no MCP imports (enforced by a test and a ruff banned-import rule); `uv.lock` committed | Pass |
| TC | Technology Constraints | Python 3.12+/uv, FastMCP `>=4.2,<5.0` per constitution v1.1.0 and [ADR-0003](../../docs/adr/0003-fastmcp-4.md) ([R1](research.md#r1-fastmcp-version)), bundled WCAG data. axe-core/Playwright and CDK not used by this feature | Pass |
| WF | Development Workflow | Branch matches spec directory; CI runs lint → type check → tests (evals N/A, `cdk synth` from deployment feature); done = acceptance scenarios pass + README meets Principle I + quickstart demo works | Exception |

**ADRs required by this plan**: [ADR-0003](../../docs/adr/0003-fastmcp-4.md) Use FastMCP 4.x (accepted 2026-12-09). Its condition, contract tests passing on 4.x, is part of this feature's definition of done.

## Project Structure

### Documentation (this feature)

```text
specs/001-wcag-criterion-lookup/
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R10
├── data-model.md        # Phase 1: entities and rules
├── quickstart.md        # Phase 1: checks and demo script
├── contracts/
│   └── get_criterion.md # Phase 1: tool input/output schemas, text rendering, errors
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
pyproject.toml               # package a11y-audit, entry point `a11y-audit`, ruff/pyright/pytest config
uv.lock
.python-version              # 3.12
.github/workflows/ci.yml     # lint → type check → tests
README.md                    # tool usage; must meet WCAG 2.2 AA

src/a11y_audit/
├── __init__.py
├── domain/                  # Plain Python. No MCP imports.
│   ├── __init__.py
│   ├── models.py            # DataSource, DefinedTerm, SuccessCriterion, CriterionSummary, LookupResult
│   ├── wcag_data.py         # load + verify hash, build criteria
│   ├── html_text.py         # W3C HTML → plain text, notes, defined terms
│   └── lookup.py            # CriterionIndex, normalization, matching
├── server/                  # Thin FastMCP layer
│   ├── __init__.py
│   ├── app.py               # FastMCP instance, tool registration, entry point (stdio / http)
│   ├── criterion_tool.py    # get_criterion: input, output schema mapping, errors
│   ├── render.py            # LookupResult → Markdown text (pure functions, no MCP imports needed)
│   └── observability.py     # JSON logging + Embedded Metric Format middleware
└── data/wcag/
    ├── wcag.json            # moved from data/wcag/wcag.json
    └── manifest.json

tests/
├── conftest.py              # in-memory MCP client fixture
├── contract/
│   └── test_get_criterion.py
└── unit/
    ├── test_wcag_data.py    # counts, levels, hierarchy, uniqueness, hash
    ├── test_html_text.py    # word-for-word for all 87, notes, defined terms
    ├── test_lookup.py       # matching rules and edge cases
    ├── test_render.py       # Markdown text rendering of each outcome
    ├── test_observability.py   # log line fields, metrics, no query text
    ├── test_startup.py      # hash mismatch and entry point
    └── test_domain_imports.py  # domain/ imports nothing from fastmcp or mcp
```

**Structure Decision**: Single Python package `a11y_audit` with the `domain/` and `server/` split the constitution
requires. The WCAG data moves from `data/wcag/` into the package so it ships with the wheel and container. No
`infra/` or `tests/evals/` yet: they arrive with the deployment and model-output features.

## Test Plan

Every case below is written before or with the code it covers (Principle V). IDs are referenced from `tasks.md`.
"All 87" cases are parametrized over every criterion in the bundled data, so a data refresh re-runs them.
The `wcag.json` loader takes an optional path so tests can point it at a tampered copy in a temporary directory.

### `tests/unit/test_wcag_data.py`: bundled data and loading

| ID | Case | Expected | Checks |
|---|---|---|---|
| D-01 | Load bundled data | 87 criteria | SC-001, Principle V |
| D-02 | Count by level and status | 31 A, 24 AA, 31 AAA, 1 obsolete (4.1.1) | Principle V |
| D-03 | Hierarchy | Each criterion's number starts with its guideline's number, and the guideline's with its principle's | Principle V |
| D-04 | Uniqueness | Numbers, names, short IDs and the 61 alt IDs are each unique; no alt ID equals a short ID | FR-002, FR-003 |
| D-05 | Number format | Every number matches `^\d+\.\d+\.\d+$` | data-model |
| D-06 | Level and status rule | `level is None` exactly when `status == "obsolete"` (all 87) | FR-006, CR-006 |
| D-07 | Versions | Non-empty, ascending, subset of 2.0/2.1/2.2 (all 87); 2.4.11 is `("2.2",)`; 4.1.1 is `("2.0", "2.1")` | US1-5, US3-1 |
| D-08 | Understanding links | Every URL is `https://www.w3.org/WAI/WCAG22/Understanding/{short_id}.html` (all 87) | CR-003, R8 |
| D-09 | Manifest | Has `source_url`, `retrieved` (ISO date), 64-hex `sha256`, `wcag_version == "2.2"`, `license_url` | Principle II |
| D-10 | Hash matches | Manifest hash equals SHA-256 of bundled `wcag.json` | Principle II |
| D-11 | Hash mismatch | Loading a copy with one byte changed raises a data-integrity error naming expected and actual hash | Principle II |
| D-12 | Missing or invalid manifest | Clear error, no partial index | Principle II |

### `tests/unit/test_html_text.py`: HTML to plain text

| ID | Case | Expected | Checks |
|---|---|---|---|
| H-01 | Word-for-word (all 87) | Words of `text` + `notes` equal words of the stripped source HTML, with note headings removed, in order | SC-001, CR-003 |
| H-02 | No markup left (all 87) | `text`, `notes` and terms contain no `<`, `>`, `](` or `http` | Clarification 2, CR-003 |
| H-03 | Paragraphs | 1.4.1 main text is one paragraph with single spaces | R5 |
| H-04 | Definition lists | 1.4.3 has three `- ` items, in order: Large Text, Incidental, Logotypes, each as `- <term>: <text>` | US1-2 |
| H-05 | Bulleted lists | A criterion with `ul`/`li` becomes `- ` lines in source order | US1-2 |
| H-06 | Single note | 1.4.1 has one note; main text doesn't contain its words | US1-3 |
| H-07 | Numbered notes | A criterion with "Note 1" and "Note 2" gives two notes, in order, without the headings | R5 |
| H-08 | Total notes | 46 notes across 29 criteria | R5 |
| H-09 | Defined terms | 1.1.1 terms start with "non-text content" then "text alternative", each with its `#dfn-` URL | US1-4 |
| H-10 | Term order and duplicates | 1.4.10 links one term twice; it appears once, at its first position | US1-4 |
| H-11 | Non-glossary links | Links to other criteria or guidelines (for example "Guideline 1.3" in 1.4.1) keep their words and add no term | Edge Cases |
| H-12 | No terms | 1.3.3, 1.4.1, 2.2.5 and 4.1.1 have no glossary links and an empty `defined_terms` | Edge Cases |
| H-13 | Inline tags | `abbr`, `code`, `cite`, `em` keep their words, drop their tags | R5 |

### `tests/unit/test_lookup.py`: matching

| ID | Input | Expected | Checks |
|---|---|---|---|
| L-01 | Every number (all 87) | found, that criterion | FR-002, SC-001 |
| L-02 | Every full name, original case and lowercase (all 87) | found, that criterion | FR-003, SC-002 |
| L-03 | Every short ID (all 87) | found | US2-4 |
| L-04 | Every alt ID | found, its criterion | US2-4 |
| L-05 | `" SC 1.4.3 "`, `"sc1.4.3"` | found 1.4.3 | US1-6 |
| L-06 | `"focus visible"`, `"FOCUS VISIBLE"` | found 2.4.7 | US2-1 |
| L-07 | `"contrast minimum"`, `"Contrast (Minimum)"` | found 1.4.3 | Edge Cases |
| L-08 | `"reflow"` | found 1.4.10 (single partial match) | US2-2 |
| L-09 | `"contrast"` | multiple: 1.4.3, 1.4.6, 1.4.11, in that order | US2-3, FR-004 |
| L-10 | `"Parsing"`, `"4.1.1"` | found 4.1.1, obsolete, no level | US3-1, FR-006 |
| L-11 | `"keyboard"` | found 2.1.1 only. Exact name beats the name without its bracketed part (2.1.3 Keyboard (No Exception)) and partial matches (2.1.2 No Keyboard Trap) | FR-003, R6 |
| L-19 | `"contrast"` again | The name-without-brackets step matches two criteria (1.4.3, 1.4.6), so it falls through to partial matching and returns all three, including 1.4.11 | FR-004, R6 |
| L-12 | `"9.9.9"`, `"no such thing"` | not found; message repeats the query and shows example inputs | US3-2, FR-007 |
| L-13 | `"1.4"`, `"1"` | not found; message says only success criteria can be looked up | Edge Cases |
| L-14 | `"1.4.3.1"`, `"1-4-3"` | not found | Edge Cases |
| L-15 | `""`, `"   "` | input error, message asks for a number or name | US3-3, FR-009 |
| L-16 | 201 characters; exactly 200 characters | 201: input error explaining the 200-character limit. 200: searched normally (not found). The domain is the only length check (research R7) | FR-009 |
| L-17 | Normalization | Punctuation and repeated spaces ignored: `"contrast,  (minimum)"` finds 1.4.3 | FR-003 |
| L-18 | Speed | 1,000 lookups of mixed inputs take under 1 second in total | SC-005 |

### `tests/unit/test_render.py`: text rendering

| ID | Case | Expected | Checks |
|---|---|---|---|
| R-01 | Found, 1.4.1 | Matches the contract example: heading, labeled fields, "W3C text (WCAG 2.2)" section, notes section, source line | CR-001, CR-003 |
| R-02 | Labels in words | Output has `Level: AA`, `Status: current`, `In WCAG versions: 2.0, 2.1, 2.2` | CR-001 |
| R-03 | Obsolete, 4.1.1 | `Level: none (obsolete)` and `Status: obsolete. Removed in WCAG 2.2` | FR-006, CR-001 |
| R-04 | Empty sections | No "Notes (informative)" or "Defined terms" heading when the lists are empty | Edge Cases |
| R-05 | Defined terms | 1.1.1 lists each term with its link, after the notes | US1-4 |
| R-06 | Multiple matches | Heading, message, one `- <number> <name>, Level <level>` line per match | US2-3, CR-001 |
| R-07 | Not found | Heading and message only | US3-2 |
| R-08 | No color, emoji or icons (all outcomes) | Output contains only plain text and Markdown structure | CR-001 |
| R-09 | W3C text separate | Server labels never appear inside the "W3C text" or "Notes" sections | CR-004 |

### `tests/unit/test_observability.py`: logging and metrics

| ID | Case | Expected | Checks |
|---|---|---|---|
| O-01 | One call | Exactly one JSON log line with `request_id`, `tool`, `outcome`, `latency_ms` | CR-009, Principle VII |
| O-02 | Metrics format | The line has the Embedded Metric Format `_aws` block with `Latency` (milliseconds) and `Errors` (count), dimension `tool` | CR-009 |
| O-03 | Error call | `Errors` is 1 and `error` names the error type; `Errors` is 0 on success | CR-009 |
| O-04 | No query text | The query string never appears in any log line, for found, not found and error calls | Principle VII |
| O-05 | Unique request IDs | Two calls get different `request_id` values | Principle VII |
| O-06 | Startup log | One JSON line with WCAG version and data hash | quickstart |
| O-07 | FastMCP's own logs | Records from the `fastmcp` loggers also come out as JSON (added during implementation: FastMCP installs its own non-JSON handlers) | Principle VII |

### `tests/unit/test_startup.py`: server start

| ID | Case | Expected | Checks |
|---|---|---|---|
| S-01 | Good data | Server builds and registers exactly one tool, `get_criterion` | FR-001 |
| S-02 | Hash mismatch | Entry point exits with a non-zero code and a message naming both hashes; no tool is served | Principle II |
| S-03 | Transport option | `--transport stdio` (default) and `--transport http` are accepted; anything else exits with a usage message | Technology Constraints |
| S-04 | Load time | `load_wcag()` finishes in under 1 second (a loose bound so CI doesn't flake; the 200 ms target is logged as `load_ms` in the startup line, O-06) | Performance Goals |

### `tests/unit/test_domain_imports.py`: layering

| ID | Case | Expected | Checks |
|---|---|---|---|
| I-01 | Imports in `domain/` | No module in `src/a11y_audit/domain/` imports `fastmcp` or `mcp` (checked by parsing the source) | Principle VIII |

### `tests/contract/test_get_criterion.py`: tool contract via the in-memory client

| ID | Case | Expected | Checks |
|---|---|---|---|
| C-01 | Tool listing | One tool `get_criterion` with the contract's description, annotations `readOnlyHint` true, `idempotentHint` true, `openWorldHint` false | Contract |
| C-02 | Input schema | Listed input schema matches the contract (`query` string, required, no extra fields, no length limits in the schema) | Principle V |
| C-03 | Output schema | Listed output schema matches the contract | Principle V |
| C-04 | Found (all 87) | Structured content validates against the output schema; `outcome == "found"`; matches the domain result | Principle V, SC-001 |
| C-05 | Rules that always hold | For found, multiple and not-found calls: the four invariants in the contract hold | Contract |
| C-06 | Text and structure agree | Text content is the rendering of the same structured result | CR-001 |
| C-07 | Source on every result | `source.wcag_version == "2.2"`, `source_url` and `license_url` present | CR-003, SC-003 |
| C-08 | `query` echoed | `query` equals the input before trimming | Contract |
| C-09 | Missing `query`, wrong type, extra field | Rejected by the input schema with an error | Principle V |
| C-10 | `""`, `"   "`, 201 characters | `isError` true with the contract's messages (asks for a number or name; explains the 200-character limit), no structured content | US3-3, FR-009 |
| C-11 | Internal failure | A forced exception gives `isError` true with the generic message; details only in logs | Contract |
| C-12 | Quickstart scenarios 1 to 10 | Each gives the outcome in the quickstart table | SC-006 |

### Not automated

- **Understanding links resolve**: an optional script requests all 87 URLs and expects status 200. Run by hand before
  release, not in CI, because CI must not depend on the network (FR-008).
- **Screen-reader check** of rendered text (quickstart "Accessibility check") and the README against WCAG 2.2 AA
  (CR-002, SC-006).
- **SC-004** (an agent resolves "contrast" in at most two lookups): checked in the demo. Contract test L-09/C-12
  covers the response that makes it possible.

## Complexity Tracking

> **Fill ONLY if the Constitution Check has an Exception that must be justified**

| Principle | Exception | Why Needed | Simpler Alternative Rejected Because | ADR |
|-----------|-----------|------------|--------------------------------------|-----|
| WF (Development Workflow) | CI runs lint → type check → tests, without the final `cdk synth` step | This feature creates no AWS infrastructure, so there is no CDK app to synthesize ([research R10](research.md#r10-scope-of-this-features-delivery)) | Adding an empty CDK app only to satisfy the step adds a dependency and code with no purpose. The deployment feature adds `infra/` and the `cdk synth` step | N/A: temporary, ends with the deployment feature |

**Closed by feature 002:** [the Lambda deployment feature](../002-lambda-deployment/plan.md) adds `infra/` and the
`cdk synth` step to the CI `check` job, so this exception no longer applies.
