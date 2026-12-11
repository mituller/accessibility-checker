# Implementation Plan: Scan a Web Page for WCAG Failures

**Branch**: `004-wcag-url-scan` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/004-wcag-url-scan/spec.md`

**Constitution**: `.specify/memory/constitution.md` v1.1.0, amended to v1.2.0 by this feature's first task (web
frontend stack, as in the reverted feature 003)

## Summary

A new MCP tool, `scan_page`, loads one public page in headless Chromium through an in-process egress proxy that
blocks private addresses and enforces the time and size limits, runs axe-core 4.14.1, and maps the results to the
WCAG success criteria of the chosen target using the bundled W3C data. Every criterion in the target lands in
exactly one outcome: failed, needs human review, no automated failures found, not tested automatically, or
obsolete; failed best-practice checks are reported separately. A shared limit of 10 scans a minute is kept in one
DynamoDB item. A React, Tailwind and shadcn/ui page at `/` calls the tool and shows the results, with a shareable
`/?url=…` address. Scanner and page ship in the existing Lambda function and image.

## Technical Context

**Language/Version**: Python 3.12+, managed with `uv` (dependencies pinned in `uv.lock`); TypeScript 6.0 for the
page (pinned in `web/package-lock.json`)

**Primary Dependencies**: FastMCP 4.x (`<5.0`); Playwright for Python 1.66.0 with Chromium headless shell; axe-core
4.14.1 (vendored); boto3 (DynamoDB limiter); page: React 19, Vite 8, Tailwind CSS 4, shadcn/ui (as feature 003,
research R8)

**MCP Transport**: Streamable HTTP (hosted) and stdio (local)

**Standards Data**: Bundled W3C WCAG 2.2 JSON with manifest; never fetched at request time. Adds a vendored
`axe.min.js` and `rules.json` with their own manifest (research R2)

**Storage**: One DynamoDB table with one item: the start times of the last 10 scans (research R6, ADR-0008). No scan
results are stored

**Testing**: `pytest` (unit, data layer, contract via in-memory MCP client, accuracy scans of fixture pages, container
self-test); Vitest and Playwright with axe for the page

**Quality Gates**: `ruff` (lint, format), `pyright`, `pytest`, `cdk synth`; for `web/`: ESLint, `tsc`, Vitest,
Playwright

**Target Platform**: AWS Lambda (arm64 container image) behind API Gateway HTTP API, per ADR-0001 and ADR-0004; CDK
(Python)

**Project Type**: MCP server (web service + library) with a web page

**WCAG Target**: Scans 2.0, 2.1 or 2.2 at A or AA (default 2.2 AA). The page itself meets 2.2 AA

**Model Output**: No

**Performance Goals**: 90% of scans of typical pages under 20 s; every scan done or stopped within 25 s (SC-002)

**Constraints**: 25 s per scan from the request's arrival, including any cold start (15 s to load, 2 s to settle, the rest for checks); 10 MB loaded per scan; 5
redirects; 10 scans a minute shared; API Gateway 29 s; Lambda 28 s and 2048 MB; response under 6 MB (about 1 MB at
worst); under $10 a month (SC-007)

**Scale/Scope**: Demo use, up to about 500 scans a month; one page per scan

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principle | How this plan complies | Status |
|---|-----------|------------------------|--------|
| I | Accessible by Default | The page meets 2.2 AA, tested per state in four browsers with axe, keyboard and 320 px checks, plus a VoiceOver review (contracts/ui-states.md). Tool output has labeled fields and a text rendering with headings; outcomes, determinations and impacts are words | Pass |
| II | Source Fidelity and Attribution | Criterion number, name, level and Understanding link come unchanged from the bundled data, with the WCAG `source` block. axe's text sits in its own fields (`what_was_wrong`, `help`) and `engine` names axe-core, its version and licence. axe file has a manifest with SHA-256, checked at start-up | Pass |
| III | Honest Results | Every finding labeled automated or partially automated, needs human review. Every criterion in the target in exactly one outcome, including "not tested automatically". No pass or conformance wording; an empty result says it doesn't mean the page meets WCAG. Target filtering by version and level; 4.1.1 reported obsolete (research R5) | Pass |
| IV | Spec-Driven, Small Features | specify → clarify (3 answers) → plan → tasks → analyze → implement. One page per scan; ships and demos alone. ADRs 0006, 0007, 0008 | Pass |
| V | Tested and Measured | Contract tests for `scan_page` (inputs, outputs, every outcome) with the in-memory client; data-layer tests for the axe-to-criterion mapping against the bundled data; accuracy scans of ≥5 fixture pages; tests written with the code. No model output | Pass |
| VI | Secure and Least Privilege | Read-only: loads, never clicks or submits. Egress proxy resolves and checks every connection (private, loopback, link-local, metadata, CGNAT, mapped IPv6), connects to the checked address, re-checks every redirect, enforces 25 s and 10 MB (R3). Role adds only `GetItem`/`PutItem` on one table. No secrets. Findings exist only in the response. Chromium's `--no-sandbox` is required on Lambda. All page traffic goes through the checking proxy, which meets the MUST for every request the page makes; a page that exploits Chromium itself could open connections outside the proxy. That residual risk is accepted by the owner under ADR-0007, and a test proves ordinary page traffic can't reach loopback, the Lambda runtime API or private addresses (tasks T020) | Exception (justified) |
| VII | Cost-Aware and Observable | Budget alarm kept; Lambda and on-demand DynamoDB scale to zero; about $0.30 a month at demo use (R12). JSON log per scan with request ID, tool, outcome, timing and host only; latency and error metrics from the existing middleware | Pass |
| VIII | Simplicity and Portability | Same function and image; one table only because an exact shared limit needs shared state (ADR-0008). Scanning, mapping, address checks and limits are plain Python in `domain/scan/` (Playwright, not MCP); FastMCP only in `server/`. Lockfiles for both toolchains | Pass |
| TC | Technology Constraints | Python 3.12/uv, FastMCP 4.x, axe-core via Playwright in headless Chromium, bundled WCAG data, CDK (Python). Web stack needs constitution v1.2.0 (first task) | Pass after amendment |
| WF | Development Workflow | Branch matches the spec folder. CI: lint → type check → tests (Python, with Chromium) → `cdk synth`, and the `web` job beside it; deploy waits for both. Done = acceptance passes + docs meet Principle I + demo works | Pass |

**ADRs required by this plan**:

- **ADR-0006** (restored and updated): web frontend with React, Tailwind and shadcn/ui, served as one file by the
  server.
- **ADR-0007** (new): scanning in the Lambda function with Chromium and an egress proxy, including the `--no-sandbox`
  risk.
- **ADR-0008** (new): a DynamoDB item for the shared scan limit.

**Post-design re-check (after Phase 1)**: unchanged. The contracts keep W3C fields and engine fields apart (II),
list every criterion once (III), and the data model keeps all limits in one domain module (VI, VIII).

## Project Structure

### Documentation (this feature)

```text
specs/004-wcag-url-scan/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── scan_page.md
│   ├── page-http.md
│   └── ui-states.md
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
src/a11y_audit/
├── domain/
│   └── scan/                    # Plain Python, no MCP imports
│       ├── limits.py            # ScanLimits
│       ├── address.py           # URL normalizing, AddressCheck, resolver interface
│       ├── proxy.py             # asyncio egress proxy: checks, byte cap
│       ├── browser.py           # Playwright: launch, load, run axe, collect PageFacts
│       ├── mapping.py           # RuleMap: axe rules → criteria, best practices
│       ├── results.py           # ScanResult building, outcomes, summary text
│       ├── limiter.py           # ScanLimiter, MemoryLimiter, DynamoLimiter
│       ├── messages.py          # Fixed wording per reason
│       └── scanner.py           # scan(request) orchestration under the 25 s budget
├── server/
│   ├── scan_tool.py             # scan_page registration, schemas, text rendering
│   ├── page.py                  # GET / (restored from 003)
│   ├── app.py                   # registers both tools and the page; --self-test, --allow-loopback-scans
│   └── observability.py         # scan log fields
└── data/
    └── axe/                     # axe.min.js, rules.json, manifest.json

tests/
├── fixtures/scan_pages/         # ≥5 pages + expected.json each
├── unit/                        # address, proxy, mapping, results, limiter, page route
├── contract/test_scan_page.py   # in-memory MCP client
├── integration/                 # accuracy scans (real Chromium), container self-test
└── infra/                       # table, IAM, memory, routes

web/                             # restored from 003, adapted: scan form, results, states
infra/a11y_infra/                # service stack: table, grant, memory, GET / route, env
scripts/                         # deploy page check (scan the page's own address)
docs/adr/                        # 0006, 0007, 0008
Dockerfile                       # web build stage; Chromium headless shell and its libraries
```

**Structure Decision**: Single project as today. Scanning is a new `domain/scan/` package beside the existing
lookup, with a thin `server/scan_tool.py`. The web page and its serving come back from feature 003's commit, adapted
to scanning.

## Complexity Tracking

Both exceptions were reviewed and accepted by the owner on 2026-12-11. A daily scan cap (a hard cost ceiling for
deliberate abuse, research R12) was offered and not added; the budget alarm and the offline switch cover it.

| Principle | Exception | Why Needed | Simpler Alternative Rejected Because | ADR |
|-----------|-----------|------------|--------------------------------------|-----|
| VI | Chromium runs with `--no-sandbox`; a Chromium exploit could bypass the proxy's address checks (residual risk against "MUST block private, loopback and link-local addresses") | Lambda has no user namespaces, so Chromium's sandbox can't start there | A separate permission-less scanner function, or Fargate, adds a service or loses scale-to-zero; mitigations (scrubbed environment, minimal role, browser per scan, egress proxy) bound the risk for a public demo | ADR-0007 |
| VIII | A DynamoDB table | FR-014 needs an exact limit shared by all callers and Lambda copies | Per-instance counters, concurrency limits and API Gateway throttling can't limit scans a minute across instances (research R6) | ADR-0008 |
