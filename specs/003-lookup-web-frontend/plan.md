# Implementation Plan: Criterion Lookup Web Page

**Branch**: `003-lookup-web-frontend` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-lookup-web-frontend/spec.md`

**Constitution**: `.specify/memory/constitution.md` v1.1.0 (this plan proposes v1.2.0, see TC below)

## Summary

The feature adds a public web page at `https://a11y.<domain>/` for looking up WCAG success criteria, built
with the owner's chosen stack: React, Tailwind CSS and shadcn/ui.

- **The page holds no data and no matching rules.** Each search is one `tools/call get_criterion` to the
  existing `/mcp` endpoint, so its answers are the tool's answers (FR-014). It shares the public limit, and
  retries a refusal once (FR-012).
- **The page is built into the server's image.** Vite builds one self-contained HTML file. The image includes
  it, and the server serves it at `GET /`. Page and server are one Lambda version, so the existing alias
  rollback covers both (FR-015).
- **The deploy check covers the page.** It loads the page in headless Chromium and looks up 1.4.3, after the
  tool check passes.
- **One server fix comes with it.** The server now lists `https://<host>` as an allowed origin, because FastMCP's
  origin guard otherwise refuses every browser call (research R3).

WCAG 2.2 AA for the page itself is the main quality bar. It's checked with axe scans of every page state in
four browsers, keyboard tests, reflow tests, and a manual VoiceOver review on macOS and iOS.

## Technical Context

**Language/Version**: Python 3.12+ with `uv` (`uv.lock`), for the server. TypeScript 6.0 on Node 22 LTS with npm
(`web/package-lock.json`), for the page. Recorded in ADR-0006 and a constitution amendment (research R11).

**Primary Dependencies**:

- **Server:** FastMCP 4.x (`<5.0`), unchanged. The page route uses FastMCP's `custom_route`, through Starlette.
- **Page:** React 19.3, Vite 8.4, Tailwind CSS 4.3, shadcn/ui (CLI 4.24) on Radix, lucide-react and
  vite-plugin-singlefile.
- **Page tests:** Vitest 5.1 with Testing Library and axe-core 4.14; Playwright 1.66 with @axe-core/playwright
  4.14; ajv 8.20.

Full list and versions: research R4.

**MCP Transport**: Streamable HTTP (hosted) and stdio (local), unchanged. The page is a new caller of the hosted
endpoint.

**Standards Data**: The bundled W3C WCAG 2.2 JSON, unchanged. The page never receives a copy of it.

**Storage**: N/A. The page stores nothing: no cookies, no local storage (FR-013).

**Testing**:

- `pytest`: the page route, origins, schema snapshot, infra, the check scripts, and the container.
- Vitest: the lookup client, state, formatting and components, with axe.
- Playwright: end to end in Chromium, Firefox, WebKit and Edge, with axe scans and the 87-criterion comparison.

**Quality Gates**:

- Python: `ruff`, `pyright`, `pytest`, `cdk synth`.
- Web: ESLint with jsx-a11y, `tsc --noEmit`, Vitest, `vite build`, Playwright.

**Target Platform**: AWS, as in feature 002: the same function, alias, HTTP API stage and domain. One added
route, `GET /`.

**Project Type**: MCP server (web service and library), plus a single-page web frontend served by the same
service.

**WCAG Target**: The page shows all criteria in the bundled 2.2 data, including obsolete ones. The page itself
conforms to WCAG 2.2 A and AA.

**Model Output**: No.

**Performance Goals**:

- Warm lookups show their result in 2 s or less, for 95% of lookups.
- A cold first lookup takes under 10 s (SC-004).
- The page is at most 120 KB gzip-compressed, which is what visitors download, and 400 KB uncompressed. React
  alone is about 210 KB uncompressed; the first build was 95 KB gzip.

**Constraints**:

- Lookups share the stage limit: rate 1 a second, burst 10. A page load is 1 request, and a lookup is 1.
- A request times out after 15 s in the browser.
- Monthly budget $5, and the page adds under $1 a month (SC-006).

**Scale/Scope**: A few visits a day. One page, one route, nine page states.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design. Both passes are below.*

| # | Principle | How this plan complies | Status |
|---|-----------|------------------------|--------|
| I | Accessible by Default | The page is the shipped artifact and targets WCAG 2.2 AA. It has an axe scan of every state in 4 browsers (E-01, E-07) and component axe tests (W-10), keyboard, reflow and text-spacing tests (E-03, E-04), and a manual VoiceOver review on macOS and iOS (quickstart 13). Status is in words, with a word label on every message (FR-007, W-11). Results use headings and labeled fields (ui-states.md) | Pass |
| II | Source Fidelity and Attribution | The page shows the tool's W3C text unchanged. Only paragraphs and lists are formed (research R5, W-09). It shows the WCAG version, the Understanding link and the source and license line. The page's own labels are visibly separate from W3C text. The data manifest is unchanged | Pass |
| III | Honest Results | No findings and no conformance claims. Obsolete criteria are shown as obsolete (FR-005, E-01 obsolete state) | Pass |
| IV | Spec-Driven, Small Features | Specify and clarify are done (3 questions). Analyze comes before implement. The feature is one page with its own demo. ADR-0006 records the frontend stack and serving decision | Pass |
| V | Tested and Measured | No new MCP tool. `get_criterion`'s contract tests are unchanged, and a schema-snapshot test (SN-01) guards the page's view of them. Tests come with each task (Test Plan). No model output | Pass |
| VI | Secure and Least Privilege | Read-only. No user-supplied URL fetches. A strict CSP with hashes, `frame-ancestors 'none'`, `nosniff` and no cookies (R8). Origin protection is kept and corrected: only `https://<host>` is allowed (R3, A-06 to A-08). No IAM changes, beyond the existing route permission CDK adds | Pass |
| VII | Cost-Aware and Observable | Same function, so it still scales to zero, and the same budget and alarms. The `GET /` route logs JSON with a request ID and no query string, and emits `Latency` and `Errors` with `tool=page` (R10, PG-06) | Pass |
| VIII | Simplicity and Portability | No new service, bucket or CDN (R1). No REST endpoint (R2). The page has no domain logic. The route is a thin server-layer module (`server/page.py`). Both lockfiles are committed | Pass |
| TC | Technology Constraints | Python, FastMCP 4.x, the bundled data and CDK (Python) are unchanged. **New: a TypeScript frontend.** The constraints list only Python, because there was no frontend. ADR-0006 and a MINOR amendment (v1.2.0) add "Web frontend: TypeScript, React, Tailwind CSS, shadcn/ui, built with Vite, pinned with `package-lock.json`" (R11). Playwright is used here for page tests, in line with the constraints' choice of Playwright and axe-core for auditing | Pass, once the amendment merges (task) |
| WF | Development Workflow | The branch name matches the spec directory. CI: Python lint, types, tests, `cdk synth`, as today, plus a `web` job: lint, types, unit tests, build, end to end. The deploy waits on both. Done means acceptance plus the docs at AA plus the demo (quickstart §5) | Pass |

**Post-design re-check (after Phase 1)**: unchanged, all Pass. The design added one server change that the
gate didn't foresee, the allowed origins (R3). It strengthens VI rather than weakening it.

**ADRs required by this plan**:

- **New: ADR-0006, "Web frontend: React, Tailwind and shadcn/ui, served as one file by the server".** It
  records the stack, the single-file build, serving from the same function (R1), and the direct MCP call (R2).
- **ADR-0002 (public access) gets a note.** The page shares the same limits.

## Project Structure

### Documentation (this feature)

```text
specs/003-lookup-web-frontend/
├── plan.md              # This file
├── research.md          # Phase 0: R1–R11
├── data-model.md        # Phase 1: LookupResponse, PageState, PageAddress, StatusMessage
├── quickstart.md        # Phase 1: local run, checks, 16 live scenarios, demo
├── contracts/
│   ├── page-http.md     # GET / and the page's POST /mcp
│   └── ui-states.md     # Structure, live region and content per state
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
web/                                  # New: the page (TypeScript, React)
├── package.json, package-lock.json
├── vite.config.ts                    # React, Tailwind, singlefile; dev proxy /mcp → :8000
├── tsconfig.json, eslint.config.js, components.json (shadcn), playwright.config.ts
├── index.html
├── src/
│   ├── main.tsx, App.tsx
│   ├── index.css                     # Tailwind, theme tokens (light/dark, contrast-checked)
│   ├── lookup/
│   │   ├── client.ts                 # One tools/call, 15 s timeout, single retry on 429
│   │   ├── state.ts                  # PageState reducer (data-model.md)
│   │   ├── address.ts                # ?q= ↔ history, page title (R7)
│   │   ├── format.ts                 # W3C text → paragraphs and lists, words unchanged (R5)
│   │   ├── types.ts                  # LookupResponse types
│   │   ├── messages.json             # Input-error wording, shared with a pytest check
│   │   └── get_criterion.schema.json # Snapshot of the tool's output schema
│   └── components/
│       ├── SearchForm.tsx, CriterionView.tsx, MatchList.tsx, StatusMessage.tsx, LiveRegion.tsx, Footer.tsx
│       └── ui/                       # shadcn: button, input, label, alert
├── src/**/*.test.ts(x)               # Vitest
└── e2e/
    ├── states.spec.ts, matching.spec.ts, parity.spec.ts, keyboard.spec.ts, layout.spec.ts,
    │   history.spec.ts, resilience.spec.ts, privacy.spec.ts, noscript.spec.ts
    └── live-check.spec.ts            # Used by the deploy check (R9)

src/a11y_audit/server/
├── app.py                            # Register the page route; allowed_origins (R3)
└── page.py                           # New: GET / handler, CSP hashes, ETag, gzip, log + metrics

scripts/
├── remote_check.py                   # Adds --page: runs e2e/live-check.spec.ts against a URL
└── deploy.py                         # Runs the page check after the tool check; rolls back on either

infra/a11y_infra/service_stack.py     # Adds the GET / route to the live alias
Dockerfile                            # New first stage: node:22-slim (pinned) builds web/ → /app/web
.dockerignore                         # Excludes web/node_modules, web/dist, test output
.github/workflows/ci.yml              # New web job (x64: Edge); deploy needs check + web; Chromium for the page check

tests/
├── unit/test_page_route.py           # New: PG-01–PG-07
├── unit/test_app_http.py             # A-06–A-09 added
├── contract/test_web_snapshot.py     # New: SN-01, SN-02
├── unit/test_check_scripts.py        # Q-05, Q-06 added
├── unit/test_deploy_script.py        # P-09, P-10 added
├── infra/test_service_stack.py       # I-22, I-23 added
└── integration/test_container.py     # K-07, K-08 added

docs/
├── adr/0006-web-frontend.md          # New
├── deploy.md                         # Page check, troubleshooting, the web job
└── (README.md)                       # "Use the web page" section
```

**Structure Decision**: The page lives in its own top-level `web/` project, with its own lockfile and tests. Its
only link to Python is the built file, which the Dockerfile copies into the image, plus two shared JSON files
that pytest checks. The server side is one new thin module in `server/`. `domain/` is untouched.

## Test Plan

Every case is written before or with the code it covers (Principle V). IDs are referenced from `tasks.md`.
Features 001 and 002's tests keep running unchanged.

### Python: `tests/unit/test_page_route.py`

Uses a temporary `A11Y_WEB_DIR` holding a small HTML file with one inline script and one inline style.

| ID | Case | Expected | Checks |
|---|---|---|---|
| PG-01 | Serve the page | `GET /` → 200, `text/html; charset=utf-8`, body equals the file | page-http |
| PG-02 | Security headers | The CSP lists exactly the SHA-256 hashes of the inline script and style, plus the fixed directives. `nosniff`, `no-referrer`, no `Set-Cookie` | R8, FR-013 |
| PG-03 | Caching | `Cache-Control: no-cache` and a strong `ETag`. The same `If-None-Match` → 304 with no body | R8 |
| PG-04 | Compression | `Accept-Encoding: gzip` → `Content-Encoding: gzip`, which decompresses to the file | R8 |
| PG-05 | Missing build | No file in `A11Y_WEB_DIR` → 503 with a plain-text message. `/mcp` still works | page-http |
| PG-06 | Log and metrics | One `page_request` JSON line with request ID, `tool: "page"`, status and latency, and no query string, even for `/?q=secret`. EMF `Latency` and `Errors` (0) with `tool=page` | R10, CR-009 |
| PG-07 | Host check | With `A11Y_ALLOWED_HOSTS` set, `GET /` with another `Host` → 421 | feature 002 R2 |

### Python: `tests/unit/test_app_http.py` (additions)

| ID | Case | Expected | Checks |
|---|---|---|---|
| A-06 | Page origin allowed | Allowed host `a11y.example.test`: `POST /mcp` with `Origin: https://a11y.example.test` → 200 and a result | R3 |
| A-07 | Other origin refused | `Origin: https://evil.example` → 403 | R3, VI |
| A-08 | No origin | MCP clients without `Origin` → 200, unchanged | R3 |
| A-09 | Allowed hosts unset | Local mode: no `allowed_origins` passed, behavior as before | R3 |

### Python: `tests/contract/test_web_snapshot.py`

| ID | Case | Expected | Checks |
|---|---|---|---|
| SN-01 | Schema snapshot | `web/src/lookup/get_criterion.schema.json` equals the tool's live output schema | FR-014, data-model |
| SN-02 | Input-error wording | `messages.json` texts equal the tool's messages for `""` and a 201-character query | FR-006 |

### Python: infra, scripts and container (additions)

| ID | File | Case | Expected | Checks |
|---|---|---|---|---|
| I-22 | `test_service_stack.py` | Page route | A route `GET /` integrates with the `live` alias. `ANY /mcp` is unchanged | R1, FR-010 |
| I-23 | `test_service_stack.py` | Limits unchanged | Stage throttle, reserved concurrency and alarms are as in feature 002 | SC-006 |
| Q-05 | `test_check_scripts.py` | Page check runs | `remote_check.py --page` runs the live-check spec with the URL's origin as base URL (a fake runner), and passes on exit 0 | R9 |
| Q-06 | `test_check_scripts.py` | Page check fails | A non-zero exit → a failed check, with the reason in words | R9 |
| P-09 | `test_deploy_script.py` | Page check after tool check | Tool passes and page fails → roll back. Both checks run again on the previous version (the page check only if it serves the page, P-11). Exit 1 | FR-015 |
| P-10 | `test_deploy_script.py` | Both pass | Exit 0. The page check runs only after the tool check passes | FR-015 |
| P-11 | `test_deploy_script.py` | Roll back to a version without the page | The previous version's `GET /` isn't 200 HTML, so only the tool check reruns, and the rollback counts as succeeded | FR-015 |
| K-07 | `test_container.py` | Image serves the page | `GET /` → 200 HTML (gzip), with the CSP hashes and the built page's title and noscript text. The `h1` is rendered by the page's script, so E-01 checks it | R1 |
| K-08 | `test_container.py` | Browser call in the image | `POST /mcp` with the allowed `Origin` → 200 | R3 |

### Web: Vitest (`web/src/**/*.test.ts(x)`)

| ID | Case | Expected | Checks |
|---|---|---|---|
| W-01 | Request shape | One `POST /mcp` with the JSON-RPC `tools/call` body and both `Accept` types. No `initialize` | page-http |
| W-02 | Outcome mapping | Fixtures for found, obsolete, multiple and not found map to the right PageState | data-model |
| W-03 | Busy retry | 429 → one retry after 2 s (fake timers) → success. 429 twice → `busy`. Never a third request | FR-012 |
| W-04 | Other failures | 500, 403, a network error and a JSON-RPC error → `error`, no retry | FR-012 |
| W-05 | Timeout | No answer in 15 s → `error` | R6 |
| W-06 | Last search wins | A second search aborts the first. Only the second's result shows | R6 |
| W-07 | Input limits | `""`, `"   "` and 201 characters → `input_error` with `messages.json` wording, and no request. 200 characters with spaces around them is sent, because the tool trims first | FR-006, FR-014 |
| W-08 | Working delay | "Working…" appears only after 1 s | R6, SC-004 |
| W-09 | Text formatting | For every fixture, the rendered text with list markers removed equals the tool's text with whitespace normalized | R5, CR-003 |
| W-10 | Component accessibility | axe-core shows no violations in jsdom for each state's rendered component | SC-002 |
| W-11 | Status messages | Each kind has its word label and an `aria-hidden` icon, and the live region gets the right sentence | FR-007, FR-008 |
| W-12 | Address and title | `?q=` read and written. The title follows R7 | FR-009 |
| W-13 | Fixtures match schema | Each fixture validates against `get_criterion.schema.json` (ajv) | FR-014 |

### Web: Playwright (`web/e2e/`), against the Python server serving the built page

| ID | Case | Expected | Checks |
|---|---|---|---|
| E-01 | Every state is clean | For idle, working, found, obsolete, multiple, not found, input error, busy and error: an axe scan with WCAG 2.0, 2.1 and 2.2 A/AA tags reports no violations, and no `console.error` or CSP violation occurs, in Chromium, Firefox, WebKit and Edge | SC-002, R8 |
| E-02 | Same answers | For all 87 criteria: the page's level, status, versions, text, notes and link equal the tool's answer fetched in the test (Chromium) | SC-001 |
| E-03 | Keyboard | Search, choose a match, Try again and footer links all work by keyboard. Focus is always visible and never obscured. The skip link works | US1 #5, SC-002 |
| E-04 | Layout | At 320 × 640 and at 1280 wide with 400% zoom: no horizontal scroll in any state. Text-spacing overrides cause no clipping | SC-005 |
| E-05 | History | Shared `/?q=1.4.6` opens 1.4.6. Back and forward restore each lookup and its title | US3, FR-009 |
| E-06 | Busy and errors | Intercepted `/mcp`: 429 then 200 → result. 429 twice → busy, then Try again → result. 500 → error | FR-012 |
| E-07 | Color schemes and motion | Scans of found and busy in dark mode and in forced colors pass. Under reduced motion, the spinner doesn't animate | Edge cases, SC-002 |
| E-08 | Privacy | No cookies and no storage. Requests only go to `/` and `/mcp` on the same origin | FR-013 |
| E-09 | No JavaScript | With JavaScript disabled, the noscript message and links show | Edge cases |
| E-10 | Live check | `live-check.spec.ts` against `BASE_URL`: `/?q=1.4.3` shows the heading "1.4.3 Contrast (Minimum)" and W3C text | R9, FR-015 |
| E-11 | Matching rules | "sc 1.4.3", " 1.4.3 ", "Contrast (Minimum)", "contrast minimum", "focus visible" and "FOCUS VISIBLE" each show the criterion the tool returns for the same input | US1 #2, #3, FR-002 |

### Not automated (quickstart)

- VoiceOver with Safari on macOS and iOS (scenario 13).
- Live busy behavior (9), speed (10), the rollback drill (14) and cost (16).

## Complexity Tracking

No exceptions. The constitution check passes. The TC row depends on the MINOR amendment, which is a task, not
an exception.
