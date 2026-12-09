---

description: "Task list for feature 001: WCAG Success Criterion Lookup"
---

# Tasks: WCAG Success Criterion Lookup

**Input**: Design documents from `/specs/001-wcag-criterion-lookup/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: REQUIRED. Constitution Principle V (NON-NEGOTIABLE) requires contract tests for every MCP tool (input schema, output schema, error cases) run with an in-memory MCP client, data-layer tests for WCAG data changes, and evaluation tasks for any LLM or model output. Test tasks come before or alongside the implementation they cover, never after. Test case IDs (D-, H-, L-, R-, O-, S-, I-, C-) refer to the Test Plan in [plan.md](plan.md#test-plan). This feature has no model output, so no evaluation tasks.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Domain logic** (plain Python, no MCP imports): `src/a11y_audit/domain/`
- **MCP server layer** (thin FastMCP 4.x wrapper): `src/a11y_audit/server/`
- **Bundled WCAG data + manifest**: `src/a11y_audit/data/wcag/`
- **Tests**: `tests/contract/`, `tests/unit/`
- **ADRs**: `docs/adr/`
- No `infra/` or `tests/evals/` in this feature ([research R10](research.md#r10-scope-of-this-features-delivery))

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [X] T001 Create `pyproject.toml` for package `a11y-audit` (import name `a11y_audit`, `src/` layout, `requires-python = ">=3.12"`, console script `a11y-audit = "a11y_audit.server.app:main"`, package data including `data/wcag/*.json`) and `.python-version` containing `3.12`
- [X] T002 Add runtime dependency `fastmcp>=4.2,<5.0` (ADR-0003, research R1) and dev dependencies `pytest`, `ruff`, `pyright` with `uv add`, then commit the generated `uv.lock`
- [X] T003 Create empty package modules per the plan's Project Structure: `src/a11y_audit/__init__.py`, `src/a11y_audit/domain/__init__.py`, `src/a11y_audit/server/__init__.py`, and the empty folders `tests/unit/` and `tests/contract/` (no `__init__.py` in `tests/`)
- [X] T004 [P] Configure `ruff` (lint + format, line length 120) in `pyproject.toml`, and add `src/a11y_audit/domain/ruff.toml` that extends the root config with a `flake8-tidy-imports` banned-api rule forbidding `fastmcp` and `mcp` imports (ruff's banned-api applies per config file, so the ban needs its own file to cover only `domain/`; test I-01 is the main guard, Principle VIII)
- [X] T005 Configure `pyright` (strict for `src/`, basic for `tests/`) and `pytest` (`testpaths = ["tests"]`, `anyio` marker) in `pyproject.toml`
- [X] T006 [P] Create CI workflow `.github/workflows/ci.yml` running on push and pull request, in order: install `uv` with `astral-sh/setup-uv` → `uv sync --locked` → `uv run ruff check .` → `uv run ruff format --check .` → `uv run pyright` → `uv run pytest`. No network access needed by tests (FR-008)
- [X] T007 Move `data/wcag/wcag.json` to `src/a11y_audit/data/wcag/wcag.json` with `mv`, then `git add` the new path (research R3; `data/` has never been committed, so `git mv` would fail), and remove the empty `data/` directory
- [X] T008 Create `src/a11y_audit/data/wcag/manifest.json` with the values in research R4, fields per data-model.md `DataSource.source_url`, `DataSource.retrieved`, `DataSource.sha256`, `DataSource.wcag_version`, `DataSource.license_url` (license: `https://www.w3.org/copyright/document-license-2023/`). Recompute the SHA-256 after the move and confirm it is unchanged; `source_url` and `retrieved` confirmed by the user (research R4 status)

**Checkpoint**: `uv sync` succeeds; `ruff`, `pyright` and `pytest` run (with no tests yet)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Data loading, HTML conversion, domain models, logging and the server shell. Every user story returns converted criteria through the server, so all of this comes first.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Tests for Phase 2 (write first, confirm they fail)

- [X] T009 [P] Write layering test I-01 in `tests/unit/test_domain_imports.py`: parse every module under `src/a11y_audit/domain/` with `ast` and fail on any import of `fastmcp` or `mcp`
- [X] T010 [P] Write data-layer tests D-01 to D-12 in `tests/unit/test_wcag_data.py`, including the tampered-copy test D-11 (copy `wcag.json` to `tmp_path`, change one byte, load with the copy's path) and missing/invalid manifest test D-12
- [X] T011 [P] Write converter tests H-01 to H-13 in `tests/unit/test_html_text.py`; H-01 and H-02 parametrized over all 87 criteria; H-01 builds its expected word list by stripping all tags from the source HTML and removing note headings ("Note", "Note 1" … "Note 4")
- [X] T012 [P] Write observability tests O-01 to O-06 in `tests/unit/test_observability.py`, capturing log output with `caplog` or a stream handler and using a throwaway test tool registered on a fresh FastMCP instance
- [X] T013 [P] Write startup tests S-02, S-03 and S-04 in `tests/unit/test_startup.py`: S-02 calls `main([], data_path=tmp_path)` with a tampered copy of the data and checks for a non-zero exit with both hashes in the message; S-03 checks `--transport stdio|http` is accepted and anything else exits with usage text; S-04 checks `load_wcag()` finishes in under 1 second
- [X] T014 Create the in-memory MCP client fixture in `tests/conftest.py`: build the server with `create_app()` and yield `fastmcp.Client(app)` inside `async with` (FastMCP 4 field names are snake_case, e.g. `output_schema`)

### Implementation for Phase 2

- [X] T015 [P] Define frozen dataclasses in `src/a11y_audit/domain/models.py` per data-model.md: `DataSource` (all fields), `DefinedTerm.term`, `DefinedTerm.url`, `SuccessCriterion.number`, `SuccessCriterion.name`, `SuccessCriterion.short_id`, `SuccessCriterion.alt_ids`, `SuccessCriterion.level`, `SuccessCriterion.status`, `SuccessCriterion.versions`, `SuccessCriterion.text`, `SuccessCriterion.notes`, `SuccessCriterion.defined_terms`, `SuccessCriterion.understanding_url`, `CriterionSummary` (all fields), and `LookupResult.outcome`, `LookupResult.message`, `LookupResult.query`, `LookupResult.criterion`, `LookupResult.matches`, `LookupResult.source` with the outcome table's rules. Use `Literal` types for level, status and outcome. Add `InputError` and `DataIntegrityError` exception classes
- [X] T016 Implement the HTML converter in `src/a11y_audit/domain/html_text.py` with `html.parser` per research R5: returns main text, notes and defined terms for one criterion's HTML. Uses `DefinedTerm` from T015. Output fields satisfy data-model.md `SuccessCriterion.text`, `SuccessCriterion.notes`, `SuccessCriterion.defined_terms` and `DefinedTerm.term`/`DefinedTerm.url` (unique by URL, first-appearance order). Makes T011 pass
- [X] T017 Implement `load_wcag(data_path: Path | None = None) -> tuple[DataSource, tuple[SuccessCriterion, ...]]` in `src/a11y_audit/domain/wcag_data.py`: read `manifest.json` and `wcag.json` via `importlib.resources` by default; verify `DataSource.sha256` (raise `DataIntegrityError` naming both hashes); flatten principles → guidelines → criteria; derive `SuccessCriterion.status` and `SuccessCriterion.level` per data-model.md (obsolete when source level is empty or name contains "Obsolete and removed"); build `SuccessCriterion.understanding_url` per research R8; run the load-time checks listed in data-model.md. Makes T010 pass (depends on T015, T016)
- [X] T018 [P] Implement JSON logging and metrics middleware in `src/a11y_audit/server/observability.py` per research R9: a stdlib `logging` JSON formatter, and a FastMCP `Middleware.on_call_tool` that logs one line per call with `request_id` (uuid4), `tool`, `outcome`, `latency_ms`, `error`, and an Embedded Metric Format `_aws` block (namespace `A11yAudit`, metrics `Latency` ms and `Errors` count, dimension `tool`). Never log tool arguments. Makes T012 pass
- [X] T019 Implement the server shell in `src/a11y_audit/server/app.py`: `create_app(data_path: Path | None = None) -> FastMCP` that calls `load_wcag`, logs one startup line with WCAG version, hash and `load_ms` (O-06, S-04), adds the middleware; and `main(argv: list[str] | None = None, data_path: Path | None = None)` (`data_path` is for tests only, not a command-line option) with `--transport stdio|http` (default stdio; http serves Streamable HTTP on `127.0.0.1:8000` at `/mcp`), exiting non-zero with the `DataIntegrityError` message on hash mismatch. Makes T013 pass (depends on T017, T018)

**Checkpoint**: `uv run pytest tests/unit` passes for I-, D-, H-, O- and S-02/S-03 tests; the server starts with no tools

---

## Phase 3: User Story 1 - Look up a criterion by number (Priority: P1) 🎯 MVP

**Goal**: An agent calls `get_criterion` with a number such as `1.4.3` (or ` SC 1.4.3 `) and gets the exact W3C wording, level, versions, notes, defined terms and Understanding link, as structured content and as text.

**Independent Test**: Call `get_criterion` with `"1.1.1"` through the in-memory client: level "A", versions 2.0/2.1/2.2, text identical in words to the source, defined terms "non-text content" and "text alternative", link to `non-text-content.html`.

### Tests for User Story 1 (REQUIRED) ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T020 [P] [US1] Write number-lookup tests L-01, L-05 and L-18 in `tests/unit/test_lookup.py`
- [X] T021 [P] [US1] Write rendering tests R-01, R-02, R-04, R-05, R-08 and R-09 for the found outcome in `tests/unit/test_render.py`, using the 1.4.1 example in [contracts/get_criterion.md](contracts/get_criterion.md#text-content-rendering-of-the-same-result) as the expected output for R-01
- [X] T022 [P] [US1] Write contract tests C-01, C-02, C-03, C-04 (all 87 numbers), C-06, C-07, C-08 and C-09 (schema rejections only; length is tested in C-10) in `tests/contract/test_get_criterion.py`, comparing listed schemas with the JSON in contracts/get_criterion.md
- [X] T023 [P] [US1] Add startup test S-01 (exactly one tool, `get_criterion`) to `tests/unit/test_startup.py`

### Implementation for User Story 1

- [X] T024 [US1] Implement `CriterionIndex` with number lookup in `src/a11y_audit/domain/lookup.py`: build the by-number key from data-model.md `SuccessCriterion.number`; `lookup(query) -> LookupResult` trims, casefolds and strips a leading `sc` (research R6 preamble), matches numbers exactly (R6 step 1), and returns `LookupResult` with `outcome="found"` and a message such as "Found success criterion 1.4.3 Contrast (Minimum).". Anything that doesn't match returns a basic `outcome="not_found"` with a message that repeats the query, so the MVP never fails on a typo; US3 (T037) adds the full messages. Makes L-01, L-05, L-18 pass
- [X] T025 [P] [US1] Implement `render_found(result) -> str` in `src/a11y_audit/server/render.py` per the contract's text rendering: heading, labeled fields in words, "W3C text (WCAG 2.2)", "Notes (informative)" and "Defined terms" sections (omitted when empty), source line. No MCP imports needed. Makes T021 pass
- [X] T026 [US1] Implement the `get_criterion` tool in `src/a11y_audit/server/criterion_tool.py`: one `query: str` parameter with no length limits in the schema (length is checked in the domain so the error can explain it, FR-009 and contract) and Pydantic output models matching the contract's output schema (mapping from data-model.md `LookupResult`, `SuccessCriterion`, `DefinedTerm`, `DataSource`, with `source.standard` constant); contract description and annotations (`readOnlyHint` true, `idempotentHint` true, `openWorldHint` false); return `ToolResult` with the rendered text and structured content (research R7)
- [X] T027 [US1] Register `get_criterion` in `create_app()` in `src/a11y_audit/server/app.py`, building one `CriterionIndex` at startup. Makes T022 and T023 pass (depends on T024–T026)

**Checkpoint**: Number lookups work end to end through the in-memory client; quickstart scenarios 1, 3, 4 and 5 pass by hand

---

## Phase 4: User Story 2 - Look up a criterion by name (Priority: P2)

**Goal**: Lookups by full name (any case), part of a name, or W3C identifier; several matches return a list to choose from.

**Independent Test**: `"focus visible"` gives the same result as `"2.4.7"`; `"contrast"` gives `multiple_matches` with 1.4.3, 1.4.6, 1.4.11 and no criterion text.

### Tests for User Story 2 (REQUIRED) ⚠️

- [X] T028 [P] [US2] Write name-lookup tests L-02, L-03, L-04, L-06, L-07, L-08, L-09, L-11, L-17 and L-19 in `tests/unit/test_lookup.py`
- [X] T029 [P] [US2] Write rendering test R-06 (multiple matches) in `tests/unit/test_render.py`
- [X] T030 [P] [US2] Write contract test C-05 for found and multiple-match calls (`"focus visible"`, `"contrast"`) in `tests/contract/test_get_criterion.py`

### Implementation for User Story 2

- [X] T031 [US2] Extend `CriterionIndex` in `src/a11y_audit/domain/lookup.py` with R6 steps 2–5: identifier keys from data-model.md `SuccessCriterion.short_id` and `SuccessCriterion.alt_ids`; normalized full-name key and the name-without-brackets key (used only when it identifies exactly one criterion) from `SuccessCriterion.name`; containment search. Several matches → `LookupResult` with `outcome="multiple_matches"`, `matches` as `CriterionSummary` sorted by number, message such as '3 success criteria match "contrast". Look up one by number.' Makes T028 pass
- [X] T032 [P] [US2] Implement `render_multiple(result) -> str` in `src/a11y_audit/server/render.py`: heading, message, one `- <number> <name>, Level <level>` line per match. Makes T029 pass
- [X] T033 [US2] Map `matches` (data-model.md `CriterionSummary.number`, `.name`, `.level`, `.status`) into the tool's output model and select the renderer by outcome in `src/a11y_audit/server/criterion_tool.py`. Makes T030 pass

**Checkpoint**: User Stories 1 and 2 both work; quickstart scenarios 2 and 6 pass

---

## Phase 5: User Story 3 - Clear answers for obsolete and unknown criteria (Priority: P3)

**Goal**: 4.1.1 is reported as obsolete; unknown queries get a helpful "not found"; empty input gets a clear error; unexpected failures give a generic error.

**Independent Test**: `"4.1.1"` returns status obsolete with no level and versions 2.0/2.1; `"9.9.9"` returns not found with example inputs; `"   "` returns a tool error asking for a number or name.

### Tests for User Story 3 (REQUIRED) ⚠️

- [X] T034 [P] [US3] Write tests L-10, L-12, L-13, L-14, L-15 and L-16 in `tests/unit/test_lookup.py`
- [X] T035 [P] [US3] Write rendering tests R-03 (obsolete) and R-07 (not found) in `tests/unit/test_render.py`
- [X] T036 [P] [US3] Write contract tests C-05 for not-found calls, C-10 (`""`, `"   "` and 201-character queries, each with the contract's message) and C-11 (force an exception by patching the index, check the generic message and that details appear only in logs) in `tests/contract/test_get_criterion.py`

### Implementation for User Story 3

- [X] T037 [US3] Complete not-found and add input-error handling in `src/a11y_audit/domain/lookup.py`: replace T024's basic not-found message with one that repeats the query and gives example inputs; a special message for one- and two-part numbers ("only success criteria can be looked up", e.g. "1.4" → try "1.4.3"); raise `InputError` with the contract's messages for empty-after-trim input and for input over 200 characters (FR-009; the only length check, since the schema has none). Makes T034 pass
- [X] T038 [P] [US3] Implement obsolete wording in `render_found` (`Level: none (obsolete)`, `Status: obsolete. Removed in WCAG 2.2`; data-model.md `SuccessCriterion.status`, `SuccessCriterion.level`) and `render_not_found(result) -> str` in `src/a11y_audit/server/render.py`. Makes T035 pass
- [X] T039 [US3] In `src/a11y_audit/server/criterion_tool.py`, turn `InputError` into `ToolError` with the contract message, and any other exception into `ToolError("The lookup failed because of a server error. Try again.")` after logging the details. Makes T036 pass

**Checkpoint**: All user stories work independently; quickstart scenarios 7–10 pass

---

## Phase N: Polish & Definition of Done

**Purpose**: Cross-cutting work and the constitution's definition of done

- [X] T040 [P] Write contract test C-12 in `tests/contract/test_get_criterion.py`: run quickstart scenarios 1–10 through the in-memory client and check each outcome in the quickstart table
- [X] T041 [P] Write `README.md`: what the server does, how to run it (stdio and HTTP), the `get_criterion` input and outcomes, and W3C attribution and license. Check it against WCAG 2.2 AA: heading order, descriptive link text, no meaning by color, tables with header rows (CR-002)
- [X] T042 [P] Create the manual link checker `scripts/check_understanding_links.py`: requests all 87 Understanding URLs and reports any that do not return 200. Not run in CI (plan, Not automated)
- [X] T043 Run the full CI sequence from `.github/workflows/ci.yml` locally (`ruff check`, `ruff format --check`, `pyright`, `pytest`) and fix any failures
- [ ] T044 Run [quickstart.md](quickstart.md) end to end with MCP Inspector, including the screen-reader check of scenarios 1, 6 and 7 (SC-006), and run `uv run python scripts/check_understanding_links.py` to confirm all 87 Understanding links return 200 (SC-003). Record both results in the pull request. **Status 2026-12-09:** quickstart scenarios 1–10 verified against the real server over stdio and HTTP with a FastMCP client (not MCP Inspector); link check 87 of 87 returned 200. **Still open:** the screen-reader check, which needs a person
- [X] T045 Confirm ADR-0003's condition: the contract tests pass on the FastMCP 4.x version locked in `uv.lock`; add a line to `docs/adr/0003-fastmcp-4.md` recording the version and date verified
- [X] T046 Remove the Sync Impact Report comment from `.specify/memory/constitution.md` before merging (it is review material only)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately. T007 before T008 (hash after move)
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories
  - T015 before T016; T015 and T016 before T017; T017 and T018 before T019
- **User Stories (Phase 3+)**: All depend on Foundational phase completion
  - US1 must finish first: it creates the tool, the index and the found renderer that US2 and US3 extend
  - US2 and US3 then touch the same three files (`lookup.py`, `render.py`, `criterion_tool.py`), so run them one after the other
- **Polish (Final Phase)**: Depends on all user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational (Phase 2) - No dependencies on other stories
- **User Story 2 (P2)**: Builds on US1's tool and index; independently testable through name queries
- **User Story 3 (P3)**: Builds on US1's tool and index; independent of US2 (its tests use numbers and unknown names only)

### Within Each User Story

- Tests MUST be written and FAIL before implementation
- Domain logic (`lookup.py`) before the server layer that wraps it
- Renderer and domain can proceed in parallel; the tool module comes last
- Story complete (tests passing) before moving to next priority

### Parallel Opportunities

- Setup: T004 and T006 in parallel (T005 edits the same `pyproject.toml` as T004, so it follows it)
- Foundational tests T009–T013 in parallel; then T015 and T018 in parallel, T016 after T015
- In each story, all test tasks marked [P] in parallel; the renderer task in parallel with the lookup task

---

## Parallel Example: User Story 1

```bash
# Launch all tests for User Story 1 together:
Task: "Write number-lookup tests L-01, L-05, L-18 in tests/unit/test_lookup.py"
Task: "Write rendering tests for the found outcome in tests/unit/test_render.py"
Task: "Write contract tests C-01 to C-04, C-06 to C-09 in tests/contract/test_get_criterion.py"
Task: "Add startup test S-01 to tests/unit/test_startup.py"

# Then, in parallel:
Task: "Implement CriterionIndex number lookup in src/a11y_audit/domain/lookup.py"
Task: "Implement render_found in src/a11y_audit/server/render.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL - blocks all stories)
3. Complete Phase 3: User Story 1
4. **STOP and VALIDATE**: Test User Story 1 independently, including contract tests
5. Demo number lookups end to end

### Incremental Delivery

1. Complete Setup + Foundational → Foundation ready
2. Add User Story 1 → Test independently → Demo (MVP!)
3. Add User Story 2 → Test independently → Demo
4. Add User Story 3 → Test independently → Demo
5. Each story adds value without breaking previous stories

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Each user story should be independently completable and testable
- Verify tests fail before implementing
- Keep MCP framework imports out of domain/ (Principle VIII)
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Avoid: vague tasks, same file conflicts, cross-story dependencies that break independence
