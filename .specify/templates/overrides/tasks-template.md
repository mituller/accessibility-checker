---

description: "Task list template for feature implementation"
---

# Tasks: [FEATURE NAME]

**Input**: Design documents from `/specs/[###-feature-name]/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: REQUIRED. Constitution Principle V (NON-NEGOTIABLE) requires contract tests for every MCP tool (input schema, output schema, error cases) run with an in-memory MCP client, data-layer tests for WCAG data changes, and evaluation tasks for any LLM or model output. Test tasks come before or alongside the implementation they cover, never after.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

**Size**: At most 20 tasks (Constitution Principle IV). More means the feature should be split. Only build what the spec and its approved "Added by the author" items call for.

**Test runs**: While working, run the tests for the code a task touches; run the full suite once before each commit. The cross-browser end-to-end suite runs in CI, and locally only when the page itself changed (Principle V).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Domain logic** (plain Python, no MCP imports): `src/[package]/domain/`
- **MCP server layer** (thin FastMCP wrapper): `src/[package]/server/`
- **Bundled WCAG data + manifest**: `src/[package]/data/`
- **Tests**: `tests/contract/`, `tests/unit/`, `tests/integration/`, `tests/evals/`
- **Infrastructure** (AWS CDK, Python): `infra/`
- **ADRs**: `docs/adr/`
- Adjust to the structure in plan.md

<!--
  ============================================================================
  IMPORTANT: The tasks below are SAMPLE TASKS for illustration purposes only.

  The /speckit-tasks command MUST replace these with actual tasks based on:
  - User stories from spec.md (with their priorities P1, P2, P3...)
  - Feature requirements and Constitution Check from plan.md
  - Entities from data-model.md
  - Tool contracts from contracts/

  Tasks MUST be organized by user story so each story can be:
  - Implemented independently
  - Tested independently
  - Delivered as an MVP increment

  DO NOT keep these sample tasks in the generated tasks.md file.
  ============================================================================
-->

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [ ] T001 Create project structure per implementation plan (domain/ and server/ split)
- [ ] T002 Initialize Python 3.12+ project with `uv`, FastMCP 4.x pinned `<5.0`, and commit `uv.lock`
- [ ] T003 [P] Configure `ruff` (lint and format) and the type checker in pyproject.toml
- [ ] T004 [P] Configure CI to run in order: lint → type check → unit and contract tests → evals (if model output) → `cdk synth`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

Examples of foundational tasks (adjust based on your project):

- [ ] T005 Write ADR(s) for decisions this feature introduces in docs/adr/ (framework, hosting, storage, auth, wildcard IAM)
- [ ] T006 [P] Bundle WCAG data with manifest (source URL, retrieval date, SHA-256) in src/[package]/data/
- [ ] T007 [P] Data-layer tests for counts, hierarchy and criterion-to-axe-tag mapping in tests/unit/test_wcag_data.py
- [ ] T008 [P] In-memory MCP client test fixture in tests/conftest.py
- [ ] T009 Structured JSON logging with request ID and tool name, redacting secrets and page content
- [ ] T010 [P] Per-tool latency and error metrics
- [ ] T011 [P] Shared response formatting: plain-text-usable, labeled fields, severity/status in words, W3C text kept separate from project guidance
- [ ] T012 [P] (If fetching URLs) SSRF guard blocking private, loopback, link-local and metadata addresses, re-checked after redirects, with timeouts and size limits, plus tests in tests/unit/test_url_guard.py
- [ ] T013 [P] CDK stack with least-privilege IAM, secrets in a managed store, and a monthly budget alarm in infra/

**Checkpoint**: Foundation ready - user story implementation can now begin in parallel

---

## Phase 3: User Story 1 - [Title] (Priority: P1) 🎯 MVP

**Goal**: [Brief description of what this story delivers]

**Independent Test**: [How to verify this story works on its own]

### Tests for User Story 1 (REQUIRED) ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [ ] T014 [P] [US1] Contract test for [tool] input schema, output schema and error cases in tests/contract/test_[tool].py
- [ ] T015 [P] [US1] Unit tests for [domain logic] in tests/unit/test_[name].py
- [ ] T016 [P] [US1] Integration test for [user journey] in tests/integration/test_[name].py
- [ ] T017 [P] [US1] (If model output) Versioned eval set and scorer with pass threshold in tests/evals/[name]/

### Implementation for User Story 1

- [ ] T018 [P] [US1] Implement [domain logic] in src/[package]/domain/[module].py (no MCP imports)
- [ ] T019 [US1] Register [tool] in src/[package]/server/[module].py as a thin read-only wrapper (depends on T018)
- [ ] T020 [US1] Label findings automated / partially automated / requires human review; list untested criteria; report obsolete criteria as obsolete
- [ ] T021 [US1] Include WCAG version and source URL with all W3C content
- [ ] T022 [US1] Add validation, error handling, logging and metrics for [tool]

**Checkpoint**: At this point, User Story 1 should be fully functional and testable independently

---

## Phase 4: User Story 2 - [Title] (Priority: P2)

**Goal**: [Brief description of what this story delivers]

**Independent Test**: [How to verify this story works on its own]

### Tests for User Story 2 (REQUIRED) ⚠️

- [ ] T023 [P] [US2] Contract test for [tool] in tests/contract/test_[tool].py
- [ ] T024 [P] [US2] Integration test for [user journey] in tests/integration/test_[name].py

### Implementation for User Story 2

- [ ] T025 [P] [US2] Implement [domain logic] in src/[package]/domain/[module].py
- [ ] T026 [US2] Register [tool] in src/[package]/server/[module].py
- [ ] T027 [US2] Integrate with User Story 1 components (if needed)

**Checkpoint**: At this point, User Stories 1 AND 2 should both work independently

---

## Phase 5: User Story 3 - [Title] (Priority: P3)

**Goal**: [Brief description of what this story delivers]

**Independent Test**: [How to verify this story works on its own]

### Tests for User Story 3 (REQUIRED) ⚠️

- [ ] T028 [P] [US3] Contract test for [tool] in tests/contract/test_[tool].py
- [ ] T029 [P] [US3] Integration test for [user journey] in tests/integration/test_[name].py

### Implementation for User Story 3

- [ ] T030 [P] [US3] Implement [domain logic] in src/[package]/domain/[module].py
- [ ] T031 [US3] Register [tool] in src/[package]/server/[module].py

**Checkpoint**: All user stories should now be independently functional

---

[Add more user story phases as needed, following the same pattern]

---

## Phase N: Polish & Definition of Done

**Purpose**: Cross-cutting work and the constitution's definition of done

- [ ] TXXX [P] Documentation updates in docs/, checked against WCAG 2.2 AA (Principle I)
- [ ] TXXX [P] Update quickstart.md with the end-to-end demo and run it
- [ ] TXXX Review IAM policies for least privilege; confirm no secrets or page content in logs
- [ ] TXXX Confirm all eval scores meet their thresholds (if model output)
- [ ] TXXX Run the full CI sequence locally once, including `cdk synth`
- [ ] TXXX If the container image, its entrypoint or the browser's flags changed: smoke-test on a temporary Lambda function, then delete it
- [ ] TXXX Code cleanup and refactoring

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories
- **User Stories (Phase 3+)**: All depend on Foundational phase completion
  - User stories can then proceed in parallel (if staffed)
  - Or sequentially in priority order (P1 → P2 → P3)
- **Polish (Final Phase)**: Depends on all desired user stories being complete

### User Story Dependencies

- **User Story 1 (P1)**: Can start after Foundational (Phase 2) - No dependencies on other stories
- **User Story 2 (P2)**: Can start after Foundational (Phase 2) - May integrate with US1 but should be independently testable
- **User Story 3 (P3)**: Can start after Foundational (Phase 2) - May integrate with US1/US2 but should be independently testable

### Within Each User Story

- Tests MUST be written and FAIL before implementation
- Domain logic before the server layer that wraps it
- Core implementation before integration
- Story complete (tests and evals passing) before moving to next priority

### Parallel Opportunities

- All Setup tasks marked [P] can run in parallel
- All Foundational tasks marked [P] can run in parallel (within Phase 2)
- Once Foundational phase completes, all user stories can start in parallel (if team capacity allows)
- All tests for a user story marked [P] can run in parallel
- Domain modules within a story marked [P] can run in parallel

---

## Parallel Example: User Story 1

```bash
# Launch all tests for User Story 1 together:
Task: "Contract test for [tool] in tests/contract/test_[tool].py"
Task: "Unit tests for [domain logic] in tests/unit/test_[name].py"
Task: "Integration test for [user journey] in tests/integration/test_[name].py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL - blocks all stories)
3. Complete Phase 3: User Story 1
4. **STOP and VALIDATE**: Test User Story 1 independently, including contract tests and evals
5. Demo end to end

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
