---

description: "Task list for feature 004: scan a web page for WCAG failures"
---

# Tasks: Scan a Web Page for WCAG Failures

**Input**: Design documents from `/specs/004-wcag-url-scan/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: REQUIRED (constitution Principle V). Contract tests for `scan_page` with the in-memory MCP client,
data-layer tests for the axe-to-criterion mapping, accuracy scans of fixture pages, and page tests with axe. No model
output, so no evaluation set. Test tasks come before the code they cover.

**Organization**: Grouped by user story. US1 and US2 are both P1 and ship together; US3 and US4 are P2.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: US1–US4 from spec.md
- Run Python with `unset VIRTUAL_ENV && uv run …`

## Path Conventions

- Domain (plain Python, no MCP imports): `src/a11y_audit/domain/scan/`
- Server (thin FastMCP layer): `src/a11y_audit/server/`
- Bundled data: `src/a11y_audit/data/axe/`, `src/a11y_audit/data/wcag/`
- Tests: `tests/unit/`, `tests/contract/`, `tests/integration/`, `tests/infra/`, `tests/fixtures/scan_pages/`
- Page: `web/` (restored from commit `a24f524`, feature 003)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Governance, dependencies, the vendored engine and the restored web toolchain

- [X] T001 Amend .specify/memory/constitution.md to v1.2.0 (MINOR): add "Web frontend: TypeScript, React, Tailwind CSS and shadcn/ui, built with Vite, pinned with `package-lock.json` (ADR-0006)" to Technology Constraints, add ESLint, `tsc` and the web tests to the quality gates, and run the web checks beside the Python ones in the CI order (as in commit `a24f524`). Remove the Sync Impact Report comment before committing
- [X] T002 [P] Restore docs/adr/0006-web-frontend.md from commit `a24f524` and update it for feature 004 (the page calls `scan_page`; the deploy page check scans the page's own address; related feature 004)
- [X] T003 [P] Write docs/adr/0007-scanning-in-lambda.md: Chromium headless shell in the function image, the in-process egress proxy, the `--no-sandbox` requirement as accepted risk with its mitigations, and the separate permission-less scanner function as the revisit option (research R1, R3; plan Complexity Tracking, accepted 2026-12-11)
- [X] T004 [P] Write docs/adr/0008-scan-limit-in-dynamodb.md: one DynamoDB item with a rolling window of scan start times, conditional writes, fail closed, `GetItem`/`PutItem` only, cost (research R6, R12)
- [X] T005 Add `playwright==1.66.0` and `boto3` (latest, pinned by `uv.lock`) to pyproject.toml dependencies and update uv.lock; register a `scan` pytest marker for tests that launch Chromium in pyproject.toml
- [X] T006 Write scripts/refresh_axe.py: download axe-core 4.14.1 from the npm registry, verify the tarball integrity, write src/a11y_audit/data/axe/axe.min.js, generate rules.json from `axe.getRules()` in Chromium, and write manifest.json (source URL, version, licence MPL-2.0, retrieval date, SHA-256 of both files) plus LICENSE-axe-core.txt; run it and commit the outputs (research R2)
- [X] T007 Restore the web toolchain from commit `a24f524` into web/: package.json, package-lock.json, tsconfig.json, eslint.config.js, vite.config.ts, components.json, index.html (title "WCAG scanner", noscript text pointing to the MCP server), scripts/check-size.mjs, playwright.config.ts, src/index.css, src/lib/utils.ts, src/components/ui/*, src/components/StatusMessage.tsx, src/components/LiveRegion.tsx, src/components/Footer.tsx, src/test/setup.ts, src/test/axe.ts, src/theme.test.ts, e2e/helpers.ts; drop everything lookup-specific; restore the web/ entries in .gitignore and .dockerignore
- [X] T008 Update .github/workflows/ci.yml: in `check`, install Chromium for Python Playwright (`uv run playwright install --with-deps --only-shell chromium`) before pytest; restore the `web` job from commit `a24f524`; `deploy` needs `[check, web]` and installs the page check (npm ci and Chromium in web/)
- [X] T009 Update Dockerfile: restore the `web` build stage and `A11Y_WEB_DIR=/app/web` from commit `a24f524`; in the runtime stage install Chromium's headless shell and its system libraries with Playwright into `/opt/ms-playwright` (`PLAYWRIGHT_BROWSERS_PATH`), readable by the `app` user; keep the image arm64

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Address checks, the egress proxy, the engine data, the browser runner, the limiter and the
infrastructure that every story needs

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Tests for Phase 2

- [X] T010 [P] Write data-layer tests in tests/unit/test_axe_data.py: manifest hashes match the files; every `wcag…` tag in rules.json maps to a criterion in the bundled WCAG data (`wcag111` → 1.1.1, `wcag1411` → 1.4.11); best-practice rules have no criterion tag; experimental rules are excluded; the criteria with no rule are the "not tested automatically" set (research R5)
- [X] T011 [P] Write tests in tests/unit/test_scan_address.py for data-model.md `ScanRequest.url` (trim, 1–2,000 code points, `https://` added when there is no scheme, only http and https, a host required) and `AddressCheck` with a fake resolver: loopback, 10/8, 172.16/12, 192.168/16, 169.254/16 including 169.254.169.254, 100.64/10, 0.0.0.0/8, multicast, reserved, IPv6 loopback, ULA, link-local, IPv4-mapped IPv6, a name with one private and one public address, ports other than 80 and 443, names that don't resolve
- [X] T012 [P] Write tests in tests/unit/test_scan_proxy.py with a fake resolver and local echo servers: `CONNECT` to an allowed host is tunnelled to the checked address; a refused host gets 403 and no connection; absolute-form http is forwarded; a resolver that answers differently on the second call can't redirect the connection (no rebinding); the byte count stops everything at data-model.md `ScanLimits.max_bytes`; closing the proxy closes every connection
- [X] T013 [P] Write tests in tests/unit/test_scan_limiter.py with a fake clock and a fake DynamoDB client: data-model.md `ScanLimits.scans_per_minute` within a rolling 60 seconds, the 11th refused, times older than 60 seconds dropped, a version conflict retried once, a store error reported as `limit_unavailable`; `MemoryLimiter` behaves the same
- [X] T014 [P] Write tests/fixtures/scan_pages/: at least 6 HTML pages, each with an expected.json listing its documented automated failures by criterion and rule (images without alt, unlabeled form fields, low contrast text, empty links and buttons, missing `lang`, duplicate ids in ARIA references and a `region` best-practice failure, a page with an inline same-origin frame and a cross-origin frame, and a clean page with no automated failures) (SC-001)

### Implementation for Phase 2

- [X] T015 [P] Implement src/a11y_audit/domain/scan/limits.py (data-model.md `ScanLimits.total_seconds`, `ScanLimits.navigation_seconds`, `ScanLimits.settle_seconds`, `ScanLimits.max_bytes`, `ScanLimits.max_redirects`, `ScanLimits.max_findings`, `ScanLimits.max_excerpt_chars`, `ScanLimits.scans_per_minute`, `ScanLimits.viewport`) and src/a11y_audit/domain/scan/messages.py (data-model.md `ScanErrorReason`, one fixed message per reason)
- [X] T016 Implement src/a11y_audit/domain/scan/address.py: `normalize_url` per data-model.md `ScanRequest.url`, `ScanTarget` per data-model.md `ScanTarget.wcag_version` and `ScanTarget.level`, `check_host` per `AddressCheck` with a resolver interface and the system resolver (makes T011 pass)
- [X] T017 Implement src/a11y_audit/domain/scan/proxy.py: an asyncio proxy on 127.0.0.1 that checks every connection with address.py, connects to the checked address, enforces `ScanLimits.max_bytes` (data-model.md) and closes all connections on `close()` (research R3; makes T012 pass)
- [X] T018 Implement src/a11y_audit/domain/scan/mapping.py: load data/axe (refuse to start with `DataIntegrityError` if a hash differs), parse criterion tags, and build `RuleMap` (data-model.md) against the WCAG data (makes T010 pass)
- [X] T019 Implement src/a11y_audit/domain/scan/limiter.py: `ScanLimiter`, `MemoryLimiter`, `DynamoLimiter` (boto3; table from `A11Y_SCAN_LIMIT_TABLE`) per research R6, allowing data-model.md `ScanLimits.scans_per_minute` in a rolling 60 seconds (makes T013 pass)
- [X] T020 Write tests/integration/test_scan_browser.py (marker `scan`) and implement src/a11y_audit/domain/scan/browser.py: launch Chromium with the flags in research R3 (proxy, `<-loopback>` bypass list, `--no-sandbox`, WebRTC limited, service workers blocked, downloads refused) and a scrubbed environment (no `AWS_*` or Lambda variables, checked by the test); a new context per scan per research R4 (`ScanLimits.viewport`, user-agent suffix, `ScanLimits.navigation_seconds` and `ScanLimits.settle_seconds` from data-model.md); inject axe into the main frame and same-origin frames, run all non-experimental rules, and return raw results plus data-model.md `PageFacts` (`PageFacts.title` cut to 200 characters, `PageFacts.unscanned_frames` counting cross-origin frames). The test scans pages set with `page.set_content`, and also loads a page whose scripts, images, frames and WebSocket try `http://127.0.0.1:<port>`, `http://localhost:9001` (the Lambda runtime API port), `http://169.254.169.254/` and a 10.x address: every attempt is refused by the proxy and nothing reaches a listener started on those loopback ports (plan Constitution Check VI, ADR-0007)
- [X] T021 Add `a11y-audit --self-test` to src/a11y_audit/server/app.py: scan an inline page with browser.py (no network) and exit 0 only if axe finds its known failure; test in tests/unit/test_startup.py
- [X] T022 [P] Add scan log fields to src/a11y_audit/server/observability.py: request ID, tool, outcome, reason, latency, bytes loaded, counts and the scanned host name only, never path, query, title or markup (research R9, CR-009); test in tests/unit/test_observability.py
- [X] T023 Update infra/a11y_infra/service_stack.py and infra/a11y_infra/limits.py: a DynamoDB table (on-demand, expiry attribute, `project` tag), a grant of only `dynamodb:GetItem` and `dynamodb:PutItem` on it, `A11Y_SCAN_LIMIT_TABLE` in the function environment, memory 2048 MB, and the `GET /` route restored from commit `a24f524`; tests in tests/infra/test_service_stack.py (routes `ANY /mcp` and `GET /`, the table, the exact IAM actions and resource, memory, no other IAM change)

**Checkpoint**: the engine runs in a browser locally and in the image, the proxy and address checks are tested, and
the infrastructure synthesizes

---

## Phase 3: User Story 1 - Scan a page and see what fails (Priority: P1) 🎯 MVP

**Goal**: Enter one public address, scan it, and see the failures by criterion with the failing elements (FR-001–
FR-004, FR-010–FR-013, FR-019)

**Independent Test**: Scan each fixture page and check that its documented automated failures appear under the
right criteria with the right elements, through the tool and on the page

### Tests for User Story 1

- [X] T024 [P] [US1] Write tests in tests/unit/test_scan_results.py: violations grouped by criterion in number order; data-model.md `CriterionResult.findings` capped at `ScanLimits.max_findings` with `CriterionResult.findings_total`; `Finding.html_excerpt` cut to `ScanLimits.max_excerpt_chars` with "…"; `Finding.determination` "automated" for violations; `Summary.text` in words with no pass or conformance wording, and the "doesn't mean the page meets WCAG" sentence when there are no failures
- [X] T025 [P] [US1] Write tests in tests/unit/test_scanner.py with a fake browser, resolver, limiter and clock: time already spent before the scan (a cold start) shortens the browser's budget, and too little left gives `timed_out`; each `ScanResult.outcome` and `ScanResult.reason` in contracts/scan_page.md "Outcomes and errors"; redirects re-checked and capped at `ScanLimits.max_redirects`; status ≥ 400 and non-HTML stop the scan; `ScanLimits.total_seconds` enforced; refused addresses don't count against the limiter
- [X] T026 [P] [US1] Write contract tests in tests/contract/test_scan_page.py with the in-memory MCP client: S-01 (schemas and defaults), S-02 (every outcome and reason), S-04 (caps) per contracts/scan_page.md, with fakes injected through `create_app`
- [X] T027 [P] [US1] Write tests/integration/test_scan_accuracy.py (marker `scan`): S-06, scan every fixture page from T014 for real through the in-memory client with a test-only address policy that allows the local fixture server; each documented failure appears under its criterion with its elements, and nothing undocumented is reported as a failure (SC-001)
- [X] T028 [P] [US1] Restore tests/unit/test_page_route.py (PG-01 to PG-07) and the allowed-origins tests in tests/unit/test_app_http.py from commit `a24f524`; add a test that the page log line never contains the query string (contracts/page-http.md)

### Implementation for User Story 1

- [X] T029 [US1] Implement src/a11y_audit/domain/scan/results.py for failures: build data-model.md `ScanResult`, `CriterionResult` (`CriterionResult.number`, `.name`, `.level`, `.understanding_url` from the bundled data unchanged), `Finding` (`Finding.locator` with ` >> ` for frames, `Finding.impact`, `Finding.what_was_wrong`, `Finding.html_excerpt` cut to `ScanLimits.max_excerpt_chars`, `Finding.determination` "automated"), `CriterionResult.findings` capped at `ScanLimits.max_findings` with `CriterionResult.findings_total`, and `Summary.text` (data-model.md) (makes T024 pass)
- [X] T030 [US1] Implement src/a11y_audit/domain/scan/scanner.py: normalize and check the address, take a limiter slot, start the proxy, run the browser, follow at most `ScanLimits.max_redirects`, apply status and content-type rules, and build the result with data-model.md `ScanResult.outcome` and `ScanResult.reason` within `ScanLimits.total_seconds` counted from the request's arrival (research R1); close the proxy and browser on every path (makes T025 pass)
- [X] T031 [US1] Implement src/a11y_audit/server/scan_tool.py and register it in src/a11y_audit/server/app.py: `scan_page` with the input and output schemas, description and annotations in contracts/scan_page.md, empty or too-long `url` as a tool error, text content with headings, `engine` and `source` blocks; `create_app` accepts a scanner for tests; the server picks `DynamoLimiter` when `A11Y_SCAN_LIMIT_TABLE` is set and `MemoryLimiter` otherwise (makes T026 and T027 pass)
- [X] T032 [US1] Restore src/a11y_audit/server/page.py and the `web_dir` and allowed-origins changes in src/a11y_audit/server/app.py from commit `a24f524`, and add `--allow-loopback-scans` (dev only; the server exits with an error if it is set while `AWS_LAMBDA_FUNCTION_NAME` is set) (makes T028 pass)
- [X] T033 [US1] Record web/src/scan/fixtures/ from real tool output: a results page with failures, a clean page, a page that didn't finish loading, and one result per refused and failed reason; add web/src/scan/types.ts from contracts/scan_page.md
- [X] T034 [US1] Write tests/contract/test_web_snapshot.py: every recorded result in web/src/scan/fixtures/*.json validates against the `scan_page` output schema, and messages in web/src/scan/messages.json match the server's wording
- [X] T035 [P] [US1] Write Vitest tests in web/src/scan/client.test.ts and web/src/scan/state.test.ts: one `tools/call scan_page` POST; 429 and `busy` → busy; network failure, 5xx and the 30-second timeout → error; the last scan wins; input limits checked after trimming (data-model.md `ScanRequest.url`); states per data-model.md `PageState`
- [X] T036 [US1] Implement web/src/scan/client.ts, web/src/scan/state.ts (data-model.md `PageState`, all nine states), web/src/scan/announce.ts and web/src/scan/messages.json (makes T035 pass)
- [X] T037 [P] [US1] Write component tests (axe clean) in web/src/components/ScanForm.test.tsx, web/src/components/ResultsView.test.tsx and web/src/App.test.tsx: the form's labels and hint, the summary, the "Failures" section with an `h4` per criterion, each finding's locator, excerpt in `<code>`, what was wrong, determination and impact in words, "And N more", the scanning state and the announcements (contracts/ui-states.md)
- [X] T038 [US1] Implement web/src/components/ScanForm.tsx, web/src/components/ResultsView.tsx, web/src/components/CriterionGroup.tsx, web/src/components/FindingItem.tsx and web/src/App.tsx with the "About these results" note (FR-016) (makes T037 pass)
- [X] T039 [P] [US1] Write web/src/scan/address.test.ts and implement web/src/scan/address.ts: `/?url=…&version=…&level=…` per data-model.md `PageAddress`, push on each scan, scan on load, rescan on back and forward, titles per contracts/ui-states.md (FR-019)
- [X] T040 [US1] Write web/e2e/page-states.ts and web/e2e/states.spec.ts (E-01 for idle, scanning, results, no_failures, input_error, refused, failed, busy, error, with `/mcp` mocked from the recorded fixtures), web/e2e/keyboard.spec.ts (E-02), web/e2e/layout.spec.ts (E-03), web/e2e/history.spec.ts (E-04), web/e2e/noscript.spec.ts and web/e2e/privacy.spec.ts, adapting 003's specs from commit `a24f524`
- [X] T041 [US1] Write web/e2e/real-scan.spec.ts (E-05): start the server with `--allow-loopback-scans` from web/playwright.config.ts and scan one fixture page from tests/fixtures/scan_pages/ through the page

**Checkpoint**: US1 works end to end: tool and page scan a page and list its failures

---

## Phase 4: User Story 2 - Know what the scan could not decide (Priority: P1)

**Goal**: Needs human review, no automated failures found, not tested automatically and obsolete, so an empty
failure list never reads as a pass (FR-005–FR-007, FR-009, FR-018)

**Independent Test**: Scan any page and check that every criterion in the target appears exactly once across the
sections, that review items carry their label, and that 4.1.1 is obsolete in 2.0 and 2.1

### Tests for User Story 2

- [X] T042 [P] [US2] Extend tests/unit/test_scan_results.py: data-model.md `CriterionResult.outcome` precedence (failed, then needs review, then no automated failures, then not tested) per research R5; `Finding.determination` "partially automated, needs human review" for incomplete items; every criterion in the target exactly once; 4.1.1 `obsolete` with any mapped results not counted as failures; best-practice rules only in `ScanResult.best_practices`, never in `Summary.failures` (FR-018)
- [X] T043 [P] [US2] Extend tests/contract/test_scan_page.py with S-03 (each criterion once; 4.1.1 obsolete in 2.0 and 2.1 targets, absent in 2.2), S-05 (best practices kept apart) and S-07 (text content has every determination in words and no conformance claim)
- [X] T044 [P] [US2] Extend web/src/components/ResultsView.test.tsx and web/e2e/states.spec.ts: sections "Needs human review", "No automated failures found", "Not tested automatically", "Obsolete" and "Best practices (not WCAG requirements)" in that order, as headings, each criterion as a link; the no_failures summary sentence

### Implementation for User Story 2

- [X] T045 [US2] Extend src/a11y_audit/domain/scan/results.py with data-model.md `CriterionResult.outcome` (all five values, precedence per research R5), `Finding.determination` "partially automated, needs human review" for incomplete items, obsolete handling and `BestPracticeResult` (makes T042 and T043 pass)
- [X] T046 [US2] Extend the text rendering in src/a11y_audit/server/scan_tool.py with every section from contracts/scan_page.md "Output"
- [X] T047 [US2] Add the review, no-failures, not-tested, obsolete and best-practice sections to web/src/components/ResultsView.tsx and web/src/components/BestPracticeGroup.tsx (makes T044 pass)

**Checkpoint**: US1 + US2 are the MVP: honest, complete results

---

## Phase 5: User Story 3 - Choose the WCAG version and level (Priority: P2)

**Goal**: Version 2.0, 2.1 or 2.2 and level A or AA, default 2.2 AA (FR-008)

**Independent Test**: Scan the same fixture at 2.2 AA and at 2.0 A; the second shows only 2.0 Level A criteria

### Tests for User Story 3

- [X] T048 [P] [US3] Write tests in tests/unit/test_scan_target.py: for data-model.md `ScanTarget.wcag_version` and `ScanTarget.level`, the criteria in each of the six targets match the bundled data's `versions` and levels; "AA" includes A
- [X] T049 [P] [US3] Extend web/src/App.test.tsx and web/e2e/history.spec.ts: the "WCAG version" and "Level" selects, defaults 2.2 and "A and AA", the choice sent to the tool and kept in the address, invalid `version` or `level` in the address shown as an input error with nothing sent

### Implementation for User Story 3

- [X] T050 [US3] Apply the target in src/a11y_audit/domain/scan/results.py and show it in the summary (makes T048 pass)
- [X] T051 [US3] Add the selects to web/src/components/ScanForm.tsx and the target to web/src/scan/address.ts (makes T049 pass)

**Checkpoint**: any of the six targets can be scanned

---

## Phase 6: User Story 4 - AI agents can run the same scan (Priority: P2)

**Goal**: The MCP tool gives agents the same findings as the page (FR-015, SC-006)

**Independent Test**: Scan the same address through the page and through an MCP client and compare

### Tests for User Story 4

- [X] T052 [P] [US4] Write web/e2e/parity.spec.ts (Chromium): for each fixture page, the findings the page shows (criteria, outcomes, rule ids, locators) equal the tool's `structuredContent` for the same address and target, fetched with `toolAnswer` against the same server (SC-006)
- [X] T053 [P] [US4] Extend tests/unit/test_check_scripts.py: the tool listing check expects `get_criterion` and `scan_page`

### Implementation for User Story 4

- [X] T054 [US4] Update scripts/remote_check.py so the tool check lists both tools and the `--full` comparison includes the `scan_page` schema (makes T053 pass)
- [X] T055 [US4] Add a "Scan from an AI tool" section to the page footer in web/src/components/Footer.tsx and to README.md, with the `claude mcp add` command and an example prompt (makes T052's page side complete)

**Checkpoint**: all four stories work independently

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T056 Restore the deploy page check from commit `a24f524` in scripts/remote_check.py (`--page`, `serves_page`) and scripts/deploy.py (page check after the tool check; on rollback only if the previous version serves the page), with web/e2e/live-check.spec.ts scanning the page's own address (`/?url=<origin>/`) and waiting for the results heading (research R10, E-06); restore the tests in tests/unit/test_check_scripts.py and tests/unit/test_deploy_script.py
- [X] T057 [P] Extend tests/integration/test_container.py: the image runs `a11y-audit --self-test`, serves the page at `GET /`, and refuses `--allow-loopback-scans` when `AWS_LAMBDA_FUNCTION_NAME` is set
- [X] T058 [P] Update docs/deploy.md (the scanner, the table, the page check, the `web` job, troubleshooting rows for a failed page check, Chromium failing to start, `limit_unavailable`, and 403 from `/mcp` in a browser) and README.md ("Scan a page" section with the address and the limits); check both against WCAG 2.2 AA (CR-002)
- [X] T059 Run the full CI sequence locally per quickstart.md §3, confirming the existing `get_criterion` contract and HTTP tests pass unchanged (FR-017), including `npx playwright test` in all four browsers and `pytest -m container`
- [X] T060 Confirm the synthesized IAM adds only `dynamodb:GetItem` and `dynamodb:PutItem` on the scan table and the `GET /` permission, that scan logs carry no path, query, title or markup (PG and T022 tests), and that no scan content is written anywhere (CR-007–CR-009)
- [ ] T061 Measure scan times locally on 5 public pages, and the deployed function's cold start plus one scan, and record them in quickstart.md "Results"; if cold start plus scan can pass API Gateway's 29 seconds, lower data-model.md `ScanLimits.navigation_seconds` and its tests (SC-002, research R1)
- [ ] T062 *(owner)* Add `web` back as a required status check in the "Protect main" ruleset, beside `check`
- [ ] T063 *(owner)* After the first deploy, run quickstart.md §4 scenarios 1–11, 13 and 14 against the live address and record the results
- [ ] T064 *(owner)* Run quickstart.md scenario 12: keyboard only, then VoiceOver with Safari on macOS and on iOS (SC-005)
- [ ] T065 *(owner)* Rehearse the demo in quickstart.md §5 end to end (SC-008)
- [ ] T066 *(owner)* After a full month, record the cost from Cost Explorer filtered by `project=a11y-audit` (scenario 15, SC-007)
- [X] T067 Cap scans at 100 a day, shared, per UTC day (FR-014a): data-model.md `ScanLimits.scans_per_day`; both limiters return `started`, `busy` or `daily_limit` and keep `day` and `day_count`, the hosted item expiring after its day; the scanner answers `busy` with the daily message; the page shows the tool's own busy message; the deploy page check passes with a warning on the daily message (tests in tests/unit/test_scan_limiter.py, tests/unit/test_scanner.py, tests/contract/test_scan_page.py, web/src)
- [X] T068 Serve `GET /robots.txt` asking all crawlers to stay out (FR-014b), with its API Gateway route, in src/a11y_audit/server/page.py and infra/a11y_infra/service_stack.py (tests PG-08 and I-22)
- [X] T069 Fix scans crashing on Lambda ("Target crashed", first deploy rolled back): run Chromium with `--no-zygote` (Lambda refuses the zygote's credential change; diagnosed on a temporary function, since deleted) and the server under `tini` (not `-s`, which Lambda refuses) to reap the browser's exited processes, in src/a11y_audit/domain/scan/browser.py and Dockerfile; record in ADR-0007 (tests in tests/integration/test_scan_browser.py and K-10 in tests/integration/test_container.py)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: T001 first (the constitution allows the web stack). T005 before T006 and before any Python
  task that imports Playwright or boto3. T007 before any web task. T009 before T021's container use and T057
- **Foundational (Phase 2)**: after Setup. Blocks all stories
- **US1 (Phase 3)**: after Phase 2
- **US2 (Phase 4)**: after US1's results.py (T029) and ResultsView (T038); ships with US1
- **US3 (Phase 5)**: after US1; independent of US2
- **US4 (Phase 6)**: after US1; independent of US2 and US3
- **Polish (Phase 7)**: after the stories it touches

### Within Phase 2

- T011 → T016 → T017 (the proxy uses the address checks); T010 → T018; T013 → T019
- T015 before T016–T020
- T016, T017, T018 → T020 → T021

### Within User Story 1

- Tests T024–T028 before T029–T032
- T029 → T030 → T031; T031 → T033 (fixtures come from real output) → T034, T035–T041
- T036 → T038 → T039 → T040 → T041

## Parallel Example: Phase 2 tests

```text
T010 tests/unit/test_axe_data.py
T011 tests/unit/test_scan_address.py
T012 tests/unit/test_scan_proxy.py
T013 tests/unit/test_scan_limiter.py
T014 tests/fixtures/scan_pages/
```

## Parallel Example: User Story 1 tests

```text
T024 tests/unit/test_scan_results.py
T025 tests/unit/test_scanner.py
T026 tests/contract/test_scan_page.py
T027 tests/integration/test_scan_accuracy.py
T028 tests/unit/test_page_route.py
```

## Implementation Strategy

### MVP (US1 + US2)

1. Phase 1 and Phase 2. Stop and check: Chromium and axe run in the image (`--self-test`), the proxy refuses private
   addresses, the infrastructure synthesizes.
2. US1, then US2. Stop and check: every fixture scans correctly through the tool and the page; every criterion
   appears once; no pass wording.
3. Deploy (the page check scans the page itself) and demo.

### Incremental delivery

4. US3 (version and level), then US4 (agent parity and docs). Each can ship on its own after the MVP.
5. Polish, then the owner tasks.

## Notes

- Restore from commit `a24f524` with `git show a24f524:<path>`; adapt, don't copy lookup-specific code.
- Never allow loopback scans through configuration in production: only a test-only policy object (T027) or the
  dev-only flag that refuses to run on Lambda (T032).
- Commit only when the owner asks.
