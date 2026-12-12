# Implementation Plan: [FEATURE]

**Branch**: `[###-feature-name]` | **Date**: [DATE] | **Spec**: [link]

**Input**: Feature specification from `/specs/[###-feature-name]/spec.md`

**Constitution**: `.specify/memory/constitution.md` v[CONSTITUTION_VERSION]

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

[Extract from feature spec: primary requirement + technical approach from research]

## Technical Context

<!--
  ACTION REQUIRED: The values below are fixed by the constitution's Technology Constraints.
  Keep them unless an ADR in docs/adr/ changes them; fill in or mark NEEDS CLARIFICATION
  only the feature-specific fields.
-->

**Language/Version**: Python 3.12+, managed with `uv` (dependencies pinned in `uv.lock`)

**Primary Dependencies**: FastMCP 4.x (`<5.0`) [plus feature-specific, e.g., Playwright + axe-core, or NEEDS CLARIFICATION]

**MCP Transport**: Streamable HTTP (hosted) and stdio (local)

**Standards Data**: Bundled W3C WCAG 2.2 JSON with manifest (source URL, retrieval date, SHA-256); never fetched at request time

**Storage**: [N/A by default. A database, queue or new service needs a spec requirement and an ADR]

**Testing**: `pytest` (unit, contract tests with an in-memory MCP client, data-layer tests) [+ evaluation set if the feature produces model output]

**Quality Gates**: `ruff` (lint, format), [`pyright` | `mypy`], `pytest`, [evals], `cdk synth`

**Target Platform**: AWS, infrastructure in AWS CDK (Python); hosting target per ADR-0001

**Project Type**: MCP server (web service + library)

**WCAG Target**: [WCAG version(s) and level(s) this feature handles, e.g., 2.2 AA, or N/A]

**Model Output**: [Yes/No. If yes: evaluation set location, version and pass threshold]

**Performance Goals**: [domain-specific, e.g., audit p95 < 15 s, lookup p95 < 200 ms or NEEDS CLARIFICATION]

**Constraints**: [e.g., fetch timeout, response-size limit, monthly budget or NEEDS CLARIFICATION]

**Scale/Scope**: [domain-specific, e.g., expected requests/day or NEEDS CLARIFICATION]

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

<!--
  ACTION REQUIRED: Fill in only the rows for principles this feature touches. Delete the other rows and name
  them once on the "Not applicable" line below. Any "Exception" MUST be justified in Complexity Tracking.
  Status values: Pass | Exception
-->

| # | Principle | How this plan complies | Status |
|---|-----------|------------------------|--------|
| I | Accessible by Default: shipped docs, demo pages and errors meet WCAG 2.2 AA; tool responses work as plain text, with severity/status in words and headings or labeled fields | [...] | [ ] |
| II | Source Fidelity and Attribution: W3C text unchanged; WCAG version and source URL in every response; project guidance in separate labeled fields; data manifest with hash | [...] | [ ] |
| III | Honest Results: each finding labeled automated / partially automated / requires human review; no conformance claims; untested criteria listed; filtering by version and level; obsolete criteria reported as obsolete | [...] | [ ] |
| IV | Spec-Driven, Right-Sized Features: builds only what the owner asked for (author additions approved); what the person sees and where results come from approved in plain words; new engines, libraries, services and permissions approved by the owner; spec about a page, at most 20 tasks; significant decisions recorded as ADRs | [...] | [ ] |
| V | Tested and Measured (NON-NEGOTIABLE): contract tests per tool (input, output, errors) with in-memory MCP client in CI; data-layer tests; model output scored against a versioned eval set with a threshold; tests written with or before code | [...] | [ ] |
| VI | Secure and Least Privilege: read-only tools; URL fetches block private/loopback/link-local/metadata addresses, re-check after redirects, enforce timeouts and size limits; least-privilege IAM (wildcards need an ADR); secrets in a managed store; audited content not stored | [...] | [ ] |
| VII | Cost-Aware and Observable: monthly budget alarm; scales to (near) zero when idle; JSON logs with request ID and tool name and no secrets or page content; latency and error metrics per tool | [...] | [ ] |
| VIII | Simplicity and Portability: simplest design that meets the spec; framework code in a thin server layer; domain logic is plain Python with no MCP imports; lockfile-pinned dependencies | [...] | [ ] |
| TC | Technology Constraints: Python 3.12+/uv, FastMCP 4.x `<5.0`, axe-core via Playwright, bundled WCAG data, AWS CDK (Python) | [...] | [ ] |
| WF | Development Workflow: branch name matches spec dir; CI order lint → type check → unit/contract tests → evals → `cdk synth`; image, entrypoint or browser-flag changes smoke-tested on a temporary Lambda function before merge; done = acceptance criteria pass + docs meet Principle I + demo works end to end | [...] | [ ] |

**Not applicable**: [Principles this feature doesn't touch, one line, e.g., "V evals (no model output), VI URL fetching"]

**New dependencies approved by the owner**: [Each new engine, library, service or cloud permission, with the date the owner approved it, or "None"]

**ADRs required by this plan**: [List new or updated ADRs in `docs/adr/`, or "None"]

## Project Structure

### Documentation (this feature)

```text
specs/[###-feature]/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command): includes the end-to-end demo
├── contracts/           # Phase 1 output (/speckit-plan command): MCP tool input/output schemas and errors
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

<!--
  ACTION REQUIRED: Replace [package] with the real package name and keep only the paths this
  feature touches, adding concrete file names. The split between domain/ (plain Python, no MCP
  imports) and server/ (thin FastMCP layer) is required by Principle VIII.
-->

```text
src/[package]/
├── domain/              # Plain Python: WCAG data, criterion↔axe mapping, auditing. No MCP imports.
├── server/              # Thin FastMCP layer: tool registration, schemas, transport
└── data/                # Bundled WCAG JSON + manifest (source URL, retrieval date, SHA-256)

tests/
├── contract/            # Per-tool contract tests via in-memory MCP client
├── unit/                # Domain logic, including WCAG data-layer tests
├── integration/         # End-to-end flows (e.g., Playwright + axe-core)
└── evals/               # Versioned evaluation sets and scoring (only if model output)

infra/                   # AWS CDK (Python) app and stacks
docs/
└── adr/                 # Architecture Decision Records
```

**Structure Decision**: [Document the selected structure and reference the real
directories captured above]

## Complexity Tracking

> **Fill ONLY if the Constitution Check has an Exception that must be justified**

| Principle | Exception | Why Needed | Simpler Alternative Rejected Because | ADR |
|-----------|-----------|------------|--------------------------------------|-----|
| [e.g., VIII] | [e.g., add DynamoDB table] | [current need] | [why in-memory or bundled data is insufficient] | [ADR-000X] |
