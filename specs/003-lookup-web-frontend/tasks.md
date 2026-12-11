---

description: "Task list for feature 003: Criterion Lookup Web Page"
---

# Tasks: Criterion Lookup Web Page

**Input**: Design documents from `/specs/003-lookup-web-frontend/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/page-http.md, contracts/ui-states.md, quickstart.md

**Tests**: REQUIRED (constitution Principle V). This feature adds no MCP tool and no model output. Feature 001's
`get_criterion` contract tests and feature 002's tests keep running unchanged. New test IDs (PG, A, SN, I, Q, P,
K, W, E) are defined in the [plan's Test Plan](plan.md#test-plan); each test task names the IDs it covers.

**Organization**: Tasks are grouped by user story so each story can be built and checked on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story from spec.md (US1, US2, US3)
- **Owner**: Tasks marked *(owner)* need the owner's AWS account, GitHub settings, devices or a screen reader, so
  they can't be completed by code changes alone

## Path Conventions

- Page (TypeScript, React): `web/` with `web/src/lookup/`, `web/src/components/`, `web/e2e/`
- Server layer: `src/a11y_audit/server/` (`domain/` is not changed by this feature)
- Infrastructure: `infra/a11y_infra/`; operational scripts: `scripts/`
- Python tests: `tests/unit/`, `tests/contract/`, `tests/infra/`, `tests/integration/`
- ADRs: `docs/adr/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: The constitution amendment, then the `web/` project, its tooling and pinned versions

- [X] T001 Amend the constitution to v1.2.0 by running `/speckit-constitution`: add "Web frontend: TypeScript, React, Tailwind CSS and shadcn/ui, built with Vite, pinned with `package-lock.json` (ADR-0006)" to Technology Constraints, and web lint, type check and tests to the CI order, in .specify/memory/constitution.md (research R11; plan TC row). Do this first: the constitution governs until it is amended, so it must merge before or with any TypeScript code
- [X] T002 Create the `web/` Vite + React + TypeScript project: web/package.json pinning the exact versions in research R4 (React 19.3.1, TypeScript 6.0.3, Vite 8.4.2, @vitejs/plugin-react 6.3.1, Tailwind 4.3.5, vite-plugin-singlefile 2.3.4, Vitest 5.1.2, Testing Library, jsdom, axe-core 4.14.1, @playwright/test 1.66.0, @axe-core/playwright 4.14.1, ESLint 10.16.0, typescript-eslint 8.75.0, eslint-plugin-jsx-a11y 6.10.2, ajv 8.20.0, lucide-react 1.90.0), `"engines": {"node": ">=22 <23"}`, scripts `dev`, `build`, `lint`, `typecheck`, `test`, `e2e`; web/index.html with `<html lang="en">`; web/src/main.tsx and an empty web/src/App.tsx; run `npm install` and commit web/package-lock.json
- [X] T003 [P] Configure web/tsconfig.json (strict, `noEmit`, `jsx: react-jsx`, `@/*` path alias to `src/*`) and web/eslint.config.js (typescript-eslint strict type-checked, eslint-plugin-jsx-a11y `strict`, ignores `dist/`, `node_modules/`, `test-results/`, `playwright-report/`)
- [X] T004 [P] Create web/vite.config.ts: React, `@tailwindcss/vite` and vite-plugin-singlefile plugins; dev server proxy `/mcp` → `http://127.0.0.1:8000`; Vitest settings (`environment: "jsdom"`, `setupFiles: ["src/test/setup.ts"]`, `include: ["src/**/*.test.{ts,tsx}"]`)
- [X] T005 [P] Initialize shadcn/ui (CLI 4.24.1): web/components.json and web/src/lib/utils.ts; add `button`, `input`, `label` and `alert` into web/src/components/ui/; web/src/index.css imports Tailwind and defines light and dark theme tokens from `prefers-color-scheme` (research R4)
- [X] T006 [P] Add `web/node_modules/`, `web/dist/`, `web/test-results/` and `web/playwright-report/` to .gitignore, and the same paths to .dockerignore, keeping existing lines (plan Source Code)
- [X] T007 [P] Create web/playwright.config.ts with `testDir: "e2e"`, so `npx playwright test` in web/ finds it: projects Chromium, Firefox, WebKit and Edge (`channel: "msedge"`); `webServer` runs `npm run build` then `A11Y_WEB_DIR=web/dist uv run a11y-audit --transport http --port 8000` from the repo root; `baseURL` from `BASE_URL` or `http://127.0.0.1:8000`; `live-check.spec.ts` excluded unless `BASE_URL` is set (quickstart §3)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The decision record, the server fixes that let a browser call `/mcp` and load `/`, and the page's
lookup client and state machine, which every story uses

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Record

- [X] T008 [P] Write docs/adr/0006-web-frontend.md: the React, Tailwind and shadcn/ui stack with versions (R4), the single-file build served by the same function (R1), the direct `tools/call` from the browser (R2), and the allowed-origins fix (R3); add a dated note to docs/adr/0002-public-access-with-throttling.md that the page's loads and lookups share the same stage limits

### Server: browser origin and page route

- [X] T009 [P] Write tests A-06 to A-09 (page origin allowed, other origin refused, no origin, allowed hosts unset) in tests/unit/test_app_http.py
- [X] T010 Add `allowed_origins = ["https://<host>" for each allowed host]` to `http_options()` in src/a11y_audit/server/app.py when `A11Y_ALLOWED_HOSTS` is set, and nothing when it isn't (research R3; makes A-06 to A-09 pass)
- [X] T011 [P] Write tests PG-01 to PG-07 in tests/unit/test_page_route.py (PG-06 checks the log line's `tool` is `page`), using a temporary `A11Y_WEB_DIR` with a small HTML file holding one inline script and one inline style (contracts/page-http.md)
- [X] T012 Implement the `GET /` handler in src/a11y_audit/server/page.py: read `index.html` from `A11Y_WEB_DIR` (default `/app/web`) once at startup; compute the CSP SHA-256 hashes of the inline scripts and styles; serve with the headers in contracts/page-http.md (content type, `no-cache`, strong ETag and 304, gzip, CSP, `nosniff`, `no-referrer`, no cookies); 503 with a plain-text message when the file is missing; one `page_request` JSON log line with `tool: "page"` and without the query string and EMF `Latency` and `Errors` with `tool=page`, reusing src/a11y_audit/server/observability.py. Register it with `custom_route` in src/a11y_audit/server/app.py, keeping the host check (research R8, R10; makes PG-01 to PG-07 pass)

### Shared contract between page and tool

- [X] T013 [P] Write tests SN-01 (snapshot equals the live output schema of `get_criterion`) and SN-02 (`messages.json` equals the tool's messages for `""` and a 201-character query) in tests/contract/test_web_snapshot.py, using the in-memory MCP client
- [X] T014 Create web/src/lookup/get_criterion.schema.json from the tool's output schema and web/src/lookup/messages.json from the tool's input-error messages (makes SN-01 and SN-02 pass)
- [X] T015 [P] Capture fixtures from the tool into web/src/lookup/fixtures/: `found-1.4.3.json`, `found-2.4.7.json`, `obsolete-4.1.1.json` (its W3C `text` is empty in the bundled data), `multiple-contrast.json`, `not-found-9.9.9.json` (each the `structuredContent` of a real `tools/call`), and write test W-13 (every fixture validates against get_criterion.schema.json with ajv) in web/src/lookup/fixtures.test.ts
- [X] T016 Define the `LookupResponse`, `Criterion`, `Match` and `Source` TypeScript types in web/src/lookup/types.ts per data-model.md `LookupResponse.outcome`, `LookupResponse.message`, `LookupResponse.query`, `LookupResponse.criterion`, `LookupResponse.matches`, `LookupResponse.source`, `Criterion.level`, `Criterion.status`, `Criterion.versions`, `Criterion.text`, `Criterion.notes`, `Criterion.defined_terms`, `Criterion.understanding_url`, `Match.level`, `Match.status` and `Source.wcag_version`

### Page test helpers, lookup client and state

- [X] T017 [P] Create web/src/test/setup.ts (Testing Library cleanup, jest-dom matchers) and web/src/test/axe.ts, a helper that runs axe-core on a container with WCAG 2.0, 2.1 and 2.2 A and AA tags and fails with the violation list (research R4: no vitest-axe)
- [X] T018 [P] Write tests W-01 (request shape: one `POST /mcp`, JSON-RPC `tools/call` body, both `Accept` types, no `initialize`), W-03 (429 → one retry after 2 s → success; 429 twice → busy; never a third request; fake timers), W-04 (500, 403, network error and JSON-RPC error → error, no retry) and W-05 (no answer in 15 s → error) in web/src/lookup/client.test.ts
- [X] T019 Implement web/src/lookup/client.ts: `lookup(query, signal)` sends one `tools/call get_criterion`, aborts after 15 s, retries a 429 once after 2 s, and returns a tagged result (`response` with a `LookupResponse`, `busy`, or `error`) per contracts/page-http.md "How the page reads the response" (makes W-01, W-03 to W-05 pass)
- [X] T020 [P] Write tests W-02 (each fixture maps to its PageState), W-06 (a second search aborts the first; only the second's result shows), W-07 (`""`, `"   "` and 201 characters → `input_error` with messages.json wording and no request; 200 characters with spaces around them is sent, because the tool trims first) and W-08 ("Working…" only after 1 s) in web/src/lookup/state.test.ts
- [X] T021 Implement the PageState reducer and a `useLookup` hook in web/src/lookup/state.ts per data-model.md `PageState` (the nine states and the listed transitions): states driven by `LookupResponse.outcome` and `Criterion.status`; the 1 s working delay; last search wins through `AbortController`; Try again re-runs the same query; input limits checked before sending, on the text trimmed of leading and trailing white space, as `domain/lookup.py` does (makes W-02, W-06 to W-08 pass)

**Checkpoint**: The server accepts browser calls and serves a built page; the page can run a lookup and track its
state. User story work can begin.

---

## Phase 3: User Story 1 - Look up a criterion by number or name (Priority: P1) 🎯 MVP

**Goal**: A visitor types "1.4.3" or a name and reads the criterion exactly as the tool returns it, by mouse,
keyboard or screen reader, on the live address, released and rolled back together with the server.

**Independent Test**: Open the page, look up "1.4.3" and "contrast minimum", and compare with the tool's answer:
wording, level, versions, notes and link are identical (E-02). The deploy check looks up 1.4.3 through the page
(E-10, P-09, P-10).

### Tests for User Story 1 (REQUIRED) ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T022 [P] [US1] Write test W-09 (for every fixture, the rendered text with list markers removed equals the tool's text with whitespace normalized) in web/src/lookup/format.test.ts
- [X] T023 [P] [US1] Write component tests in web/src/components/CriterionView.test.tsx (the found fixtures: `h2` "<number> <name>", the `<dl>` labels Level, Status, In WCAG versions and Source, "W3C text", "Notes (W3C)", "Defined terms (W3C)", the Understanding link, the source line; W-10 axe clean) and web/src/components/StatusMessage.test.tsx (W-11: each kind has its word label and an `aria-hidden` icon; W-10 axe clean)
- [X] T024 [P] [US1] Write tests in web/src/App.test.tsx: idle shows the `h1`, labeled search field with its hint, Look up button, skip link, landmarks and footer links (FR-011); a found lookup puts "Found <number> <name>" in the polite live region without moving focus (W-11, FR-008); busy and error show their messages and a Try again button that re-runs the lookup; W-10 axe clean for idle, working, found, busy and error
- [X] T025 [P] [US1] Write Playwright tests against the built page and the Python server: web/e2e/states.spec.ts (E-01 for idle, working, found, busy and error, in all four browsers; every E-01 scan also fails on any `console.error` or `securitypolicyviolation` event), web/e2e/matching.spec.ts (E-11, US1 scenarios 2 and 3: "sc 1.4.3", " 1.4.3 ", "Contrast (Minimum)", "contrast minimum", "focus visible" and "FOCUS VISIBLE" each show the criterion the tool returns for the same input), web/e2e/parity.spec.ts (E-02: all 87 criteria by number equal the tool's answer fetched in the test, Chromium), web/e2e/keyboard.spec.ts (E-03: search, Try again, footer links and skip link by keyboard, focus visible and not obscured), web/e2e/layout.spec.ts (E-04: 320 × 640 and 400% zoom, no horizontal scroll; text-spacing overrides cause no clipping), web/e2e/resilience.spec.ts (E-06, with `/mcp` intercepted), E-07 (dark mode, forced colors, reduced motion) in web/e2e/states.spec.ts, web/e2e/privacy.spec.ts (E-08) and web/e2e/noscript.spec.ts (E-09)
- [X] T026 [P] [US1] Write web/e2e/live-check.spec.ts (E-10): with `BASE_URL`, open `/?q=1.4.3` and wait for the heading "1.4.3 Contrast (Minimum)" and its W3C text (research R9). Until US3 adds address handling, the spec submits "1.4.3" in the form if `?q=` isn't read yet
- [X] T027 [P] [US1] Write tests K-07 (the image serves `GET /` as HTML with the CSP header and the page's title and noscript text; the `h1` is rendered by script) and K-08 (`POST /mcp` with the allowed `Origin` → 200) in tests/integration/test_container.py
- [X] T028 [P] [US1] Write tests I-22 (a `GET /` route integrates with the `live` alias; `ANY /mcp` unchanged) and I-23 (stage throttle, reserved concurrency and alarms as in feature 002) in tests/infra/test_service_stack.py
- [X] T029 [P] [US1] Write tests Q-05 (`remote_check.py --page` runs the live-check spec with the URL's origin as `BASE_URL`, through a fake runner, and passes on exit 0) and Q-06 (a non-zero exit is a failed check with the reason in words) in tests/unit/test_check_scripts.py
- [X] T030 [P] [US1] Write tests P-09 (tool passes, page fails → roll back, both checks rerun on the previous version, exit 1), P-10 (both pass → exit 0; the page check runs only after the tool check passes) and P-11 (rolling back to a version without the page: `GET /` on it isn't 200 with HTML, so only the tool check reruns, and the rollback is reported as succeeded) in tests/unit/test_deploy_script.py

### Implementation for User Story 1

- [X] T031 [P] [US1] Implement web/src/lookup/format.ts: split `Criterion.text` (data-model.md `Criterion.text`) into blocks at blank lines and lines starting with `- ` into list items, changing no words (research R5; makes W-09 pass)
- [X] T032 [P] [US1] Implement web/src/components/StatusMessage.tsx on the shadcn `alert`, per data-model.md `StatusMessage` (kind, word label, decorative lucide icon with `aria-hidden`, colors in light and dark themes that meet 4.5:1 for text and 3:1 for icons and borders; never yellow text on white) (makes W-11 pass)
- [X] T033 [US1] Implement web/src/components/CriterionView.tsx for a current criterion, per contracts/ui-states.md `found`, reading data-model.md `Criterion.level`, `Criterion.versions`, `Criterion.notes`, `Criterion.defined_terms`, `Criterion.understanding_url` and `Source.wcag_version`; W3C text through format.ts, with the "W3C text" section left out when data-model.md `Criterion.text` is empty, kept visibly separate from the page's own labels (CR-004); long words and URLs wrap (makes T023 pass)
- [X] T034 [P] [US1] Implement web/src/components/SearchForm.tsx (`role="search"`, visible label "Criterion number or name", `<input type="search">` with the hint linked by `aria-describedby`, Look up button, targets at least 24 × 24 CSS pixels), web/src/components/LiveRegion.tsx (one polite region with the sentences in contracts/ui-states.md) and web/src/components/Footer.tsx (README, WCAG 2.2 and "Use it from an AI tool" with the MCP address and the `claude mcp add` command; FR-011)
- [X] T035 [US1] Compose web/src/App.tsx: skip link "Skip to results", header, `main` with the `h1` "Look up a WCAG success criterion", SearchForm, the results `<section aria-labelledby>` with its `h2`, LiveRegion and Footer; render idle, working (spinner and "Working…"), found, busy and error from `useLookup` (Try again buttons); focus never moves on a result (FR-008, FR-012; makes T024 pass)
- [X] T036 [US1] Finish web/src/index.css and web/index.html: 2px focus outlines at 3:1 in both themes, forced-colors rules keeping borders and outlines, `prefers-reduced-motion` stopping the spinner and transitions, reflow at 320 px, and the `<noscript>` message with the MCP address and README link (contracts/ui-states.md "Display rules"; makes E-04, E-07 and E-09 pass)
- [X] T037 [US1] Run `npm run build` in web/ and confirm web/dist/index.html is one self-contained file within budget; add a `check-size` step to the `build` script in web/package.json that fails above 120 KB gzip or 400 KB uncompressed (plan Performance Goals, revised during implementation: the first build was 299 KB uncompressed and 95 KB gzip)
- [X] T038 [US1] Add a first stage to Dockerfile: `node:22-slim` pinned by digest, `npm ci` and `npm run build` in web/, and copy web/dist/index.html to `/app/web/index.html` in the final image; set `A11Y_WEB_DIR=/app/web` (research R1; makes K-07 and K-08 pass)
- [X] T039 [US1] Add the `GET /` route to the HTTP API in infra/a11y_infra/service_stack.py, integrated with the `live` alias like `ANY /mcp`, with no change to limits or alarms (FR-010; makes I-22 and I-23 pass)
- [X] T040 [US1] Add `--page` to scripts/remote_check.py: run `npx playwright test e2e/live-check.spec.ts --project=chromium` in web/ with `BASE_URL` set to the URL's origin, retrying like the tool check, and report pass or fail in words (research R9; makes Q-05 and Q-06 pass)
- [X] T041 [US1] Update scripts/deploy.py: after the tool check passes, run the page check; if either fails, roll `live` back and rerun the tool check on the previous version, plus the page check if that version serves the page (`GET /` returns 200 HTML); exit 1 (FR-015; makes P-09 to P-11 pass)
- [X] T042 [US1] Update .github/workflows/ci.yml: a new `web` job on `ubuntu-24.04` (x64, for Edge) with Node 22 and `uv`, running `npm ci`, lint, typecheck, `npm test`, `npm run build`, then `npx playwright install --with-deps chromium firefox webkit msedge` and `npx playwright test`; the `deploy` job `needs: [check, web]`, sets up Node 22, runs `npm ci` in web/ and `npx playwright install --with-deps chromium` before deploying (plan WF row)

**Checkpoint**: The MVP works locally and in CI: a criterion lookup by number or name, accessible in all four
browsers, packaged in the image and covered by the deploy check.

---

## Phase 4: User Story 2 - Choose among several matches, and understand obsolete and unknown criteria (Priority: P2)

**Goal**: Broad words give a list to choose from, 4.1.1 is reported as obsolete, and unknown or invalid input is
explained.

**Independent Test**: Enter "contrast" and choose each of the three matches. Enter "4.1.1" and "9.9.9", and check
the obsolete and not-found messages against the tool's answers. Submit an empty search and 201 characters.

### Tests for User Story 2 (REQUIRED) ⚠️

- [X] T043 [P] [US2] Write component tests in web/src/components/MatchList.test.tsx (the `multiple-contrast` fixture: `h2` "3 criteria match "contrast"", items "<number> <name>, Level <level>" sorted by number, each a link to `/?q=<number>`; no criterion text; W-10 axe clean)
- [X] T044 [P] [US2] Add component tests to web/src/components/CriterionView.test.tsx for the `obsolete-4.1.1` fixture (no "W3C text" section and no empty heading, because its text is empty; Level "none (obsolete)", Status "obsolete. Removed in WCAG 2.2", a Warning status message, versions 2.0 and 2.1, W-10 axe clean) and to web/src/App.test.tsx for not_found (Warning with the tool's message; live region "No criterion matches 9.9.9") and input_error (`aria-invalid="true"`, the Error message under the field linked by `aria-describedby` and announced, no request; W-10, W-11)
- [X] T045 [P] [US2] Extend web/e2e/states.spec.ts with E-01 for obsolete, multiple, not_found and input_error in all four browsers, and web/e2e/keyboard.spec.ts with choosing a match by keyboard (E-03); extend web/e2e/layout.spec.ts to cover these states (E-04)

### Implementation for User Story 2

- [X] T046 [P] [US2] Implement web/src/components/MatchList.tsx from data-model.md `LookupResponse.matches` (`Match.number`, `Match.name`, `Match.level`), with the count in words (FR-004; makes T043 pass)
- [X] T047 [US2] Extend web/src/components/CriterionView.tsx for `Criterion.status = "obsolete"` and `Criterion.level = null` (data-model.md `Criterion.status`, `Criterion.level`): no conformance level, the obsolete Warning, and live-region text "Found <number> <name>, obsolete" (FR-005)
- [X] T048 [US2] Wire the `multiple`, `not_found` and `input_error` states into web/src/App.tsx and web/src/components/SearchForm.tsx: the not-found Warning shows `LookupResponse.message` as written (data-model.md `LookupResponse.message`); the input error uses messages.json and sets `aria-invalid` and `aria-describedby` on the field (FR-006; makes T044 and T045 pass)

**Checkpoint**: All lookup outcomes from the tool are shown and announced correctly.

---

## Phase 5: User Story 3 - Share a link to a criterion (Priority: P3)

**Goal**: Each search has its own address, which can be shared, bookmarked and reached with back and forward, and
the title names what is shown.

**Independent Test**: Look up 1.4.6, open its address in a new private window, and see 1.4.6. Look up three
criteria and press back twice; each earlier one returns with its title.

### Tests for User Story 3 (REQUIRED) ⚠️

- [X] T049 [P] [US3] Write test W-12 (read `q` from the address; push `/?q=<text>` on each search; titles per research R7: "<number> <name> – WCAG lookup", "Search: <text> – WCAG lookup", "WCAG lookup") in web/src/lookup/address.test.ts
- [X] T050 [P] [US3] Write web/e2e/history.spec.ts (E-05): `/?q=1.4.6` opens 1.4.6; back and forward restore each lookup and its title; an address naming 9.9.9 shows the same not-found message; choosing a match from the list pushes a history entry without a full page load

### Implementation for User Story 3

- [X] T051 [US3] Implement web/src/lookup/address.ts per data-model.md `PageAddress` (`/` and `/?q=<text>`, URL-encoded as typed): read on load, `pushState` on each search, `popstate` re-runs the lookup, and the title follows R7 (makes W-12 pass)
- [X] T052 [US3] Wire address.ts into web/src/App.tsx and web/src/lookup/state.ts: an address with `q` starts a lookup on load; MatchList links run the lookup in place through `pushState` instead of reloading; remove the form-submit fallback from web/e2e/live-check.spec.ts so it opens `/?q=1.4.3` directly (FR-009; makes E-05 and E-10 pass)

**Checkpoint**: All three stories work on their own and together.

---

## Phase 6: Polish & Definition of Done

**Purpose**: Documentation, the live checks and the constitution's definition of done

- [X] T053 [P] Update docs/deploy.md (the page check in the deploy, the `web` CI job, a troubleshooting row for a failed page check and for a 403 from `/mcp` in the browser) and README.md (a "Use the web page" section with the address); check both against WCAG 2.2 AA (Principle I; SC-007)
- [X] T054 [P] Fix the stale file name in specs/003-lookup-web-frontend/data-model.md ("Input error" names `messages.ts`; the file is `web/src/lookup/messages.json`)
- [X] T055 Run the full CI sequence locally: `uv run ruff check`, `uv run pyright`, `uv run pytest`, `uv run pytest -m container`, `uv run --group infra pytest tests/infra`, `npx --prefix infra cdk synth` with the placeholder context, and in web/ `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`, `npx playwright test` (quickstart §3)
- [X] T056 Confirm no query text in logs (PG-06), no cookies or storage (E-08), and no IAM change other than the route permission in the synthesized template (Principle VI)
- [ ] T057 *(owner)* Add `web` as a required status check in the "Protect main" ruleset on GitHub, beside `check`
- [ ] T058 *(owner)* After the first deploy with the page, run quickstart §4 scenarios 1 to 12, 14 and 15 against the live address, including the rollback drill (14) with a version whose page fails only in Lambda, and record the results in a "Results" section of specs/003-lookup-web-frontend/quickstart.md
- [ ] T059 *(owner)* Run quickstart scenario 13: VoiceOver with Safari on macOS and on iOS through scenarios 2 to 7, and record the result (SC-002)
- [ ] T060 *(owner)* Rehearse the demo in quickstart §5 end to end and record it (SC-007)
- [ ] T061 *(owner)* After a full month, record the page's cost from Cost Explorer filtered by `project=a11y-audit` (scenario 16, SC-006)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies. T001 (the constitution amendment) comes first, then T002; T003 to T007
  follow T002 in parallel.
- **Foundational (Phase 2)**: Depends on Setup. BLOCKS all user stories.
  - T010 needs T009; T012 needs T011; T014 needs T013; T016 needs T015; T019 needs T018; T021 needs T019 and T020.
  - T008 can run at any time in this phase.
- **User Stories (Phase 3 to 5)**: Depend on Foundational.
- **Polish (Phase 6)**: Depends on the stories being done. T058 to T061 need a deploy from `main`.

### User Story Dependencies

- **US1 (P1)**: Starts after Foundational. No dependency on other stories.
- **US2 (P2)**: Starts after Foundational. Reuses US1's CriterionView, App and SearchForm (T033 to T035), so in
  practice it follows US1. Its match links work as plain links until US3.
- **US3 (P3)**: Starts after Foundational. T052 touches App.tsx, MatchList.tsx and live-check.spec.ts, so it
  follows US1 and US2.

### Within Each User Story

- Tests are written first and fail before implementation.
- Lookup modules (`web/src/lookup/`) before components, components before App.tsx.
- In US1, the page works locally (T031 to T037) before packaging and release (T038 to T042).

### Parallel Opportunities

- Setup: T003 to T007.
- Foundational: T008, T009, T011, T013, T015, T017, T018 and T020 (all different files).
- US1 tests: T022 to T030. US1 implementation: T031, T032 and T034 together; T038 to T040 together once the page
  builds.
- US2 tests: T043 to T045. US3 tests: T049 and T050.
- Polish: T053 and T054.

---

## Parallel Example: User Story 1

```bash
# Launch all tests for User Story 1 together:
Task: "Write test W-09 in web/src/lookup/format.test.ts"
Task: "Write component tests in web/src/components/CriterionView.test.tsx and StatusMessage.test.tsx"
Task: "Write Playwright tests in web/e2e/states.spec.ts, matching.spec.ts, parity.spec.ts, keyboard.spec.ts, layout.spec.ts, ..."
Task: "Write tests K-07 and K-08 in tests/integration/test_container.py"
Task: "Write tests I-22 and I-23 in tests/infra/test_service_stack.py"
Task: "Write tests Q-05 and Q-06 in tests/unit/test_check_scripts.py"
Task: "Write tests P-09 and P-10 in tests/unit/test_deploy_script.py"

# Then the independent implementation pieces:
Task: "Implement web/src/lookup/format.ts"
Task: "Implement web/src/components/StatusMessage.tsx"
Task: "Implement SearchForm.tsx, LiveRegion.tsx and Footer.tsx"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational, including the origin fix and the page route.
3. Complete Phase 3: User Story 1, including the image, route, page check and CI job.
4. **STOP and VALIDATE**: run the US1 tests, then deploy and run quickstart scenarios 1 to 3 and 8.
5. Demo steps 1 and 4 to 5.

### Incremental Delivery

1. Setup + Foundational → the server accepts browser lookups and serves a page.
2. Add US1 → test → deploy (MVP: lookup by number or name, released with the server).
3. Add US2 → test → deploy (matches, obsolete, not found, input errors).
4. Add US3 → test → deploy (shareable addresses and history).
5. Polish → documentation, live scenarios, VoiceOver review, demo.

---

## Notes

- [P] tasks = different files, no dependencies on incomplete tasks.
- The page holds no WCAG data and no matching rules (FR-014). Only input limits are checked in the browser.
- Keep MCP framework imports out of `domain/` (Principle VIII). This feature doesn't touch `domain/`.
- Commit only when the owner asks. Stop at any checkpoint to validate a story on its own.
