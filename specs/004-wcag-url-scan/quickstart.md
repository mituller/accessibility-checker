# Quickstart: Scan a Web Page for WCAG Failures

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

How to prove the feature works, locally and live. Expected shapes are in
[contracts/scan_page.md](contracts/scan_page.md) and [contracts/ui-states.md](contracts/ui-states.md).

## 1. Prerequisites

- `uv`, Node.js 22, Docker (for the container test).
- Chromium for Python Playwright, once per machine:
  `unset VIRTUAL_ENV && uv run playwright install --only-shell chromium`
- In `web/`: `npm ci` and `npx playwright install chromium firefox webkit msedge`.

## 2. Run it locally

```bash
(cd web && npm run build)
A11Y_WEB_DIR=web/dist uv run a11y-audit --transport http
```

Open `http://127.0.0.1:8000/` and scan `https://www.w3.org/WAI/demos/bad/before/home.html`.

**Expected**: within about 20 seconds, results for WCAG 2.2 AA, with failures under 1.1.1 Non-text Content and
others, each with failing elements; then "Needs human review", "No automated failures found", "Not tested
automatically" and "Best practices (not WCAG requirements)". The address bar shows `/?url=…&version=2.2&level=AA`.

To scan the local fixture pages from the page, add `--allow-loopback-scans` (refused on Lambda).

## 3. Checks (same as CI)

```bash
uv run ruff check . && uv run ruff format --check . && uv run pyright
uv run pytest                       # unit, data layer, contract, accuracy (real Chromium)
uv run pytest -m container          # includes a11y-audit --self-test in the image
uv run --group infra pytest tests/infra
npx --prefix infra cdk synth -c account=111111111111 -c region=us-east-1 -c domainName=example.com \
  -c hostedZoneId=Z0000000000000 -c alertEmail=alerts@example.com -c version=0000000000000000000000000000000000000000
cd web && npm run lint && npm run typecheck && npm test && npm run build && npx playwright test
```

**Expected**: all pass. The synthesized service stack has routes `ANY /mcp` and `GET /`, a DynamoDB table, a
function with 2048 MB, and an IAM policy allowing only `dynamodb:GetItem` and `dynamodb:PutItem` on that table
besides logs.

## 4. Scenarios (live, after deploy)

| # | Do | Expect |
|---|---|---|
| 1 | Scan the W3C BAD "before" home page | Failures under 1.1.1 and more, elements listed, summary in words (US1) |
| 2 | Read the whole result | Every criterion of 2.2 AA appears once across the sections (US2, SC-003) |
| 3 | Scan the W3C BAD "after" home page | Fewer failures; if none, the "doesn't mean the page meets WCAG" sentence |
| 4 | Choose WCAG 2.0, A only, and scan the same page | Only 2.0 A criteria; 4.1.1 under Obsolete (US3) |
| 5 | Copy the address, open it in a private window | The same scan runs again (FR-019) |
| 6 | Back and forward | Each scan re-runs |
| 7 | Scan `http://127.0.0.1/`, `http://169.254.169.254/`, `http://10.0.0.1/` | Refused, nothing fetched (SC-004) |
| 8 | Scan a URL that redirects to a private address (for example a public redirect service pointing to `http://127.0.0.1/`) | Refused after the redirect |
| 9 | Scan a PDF and a 404 address | "not a web page" and "error (status 404)" |
| 10 | Start 11 scans within a minute | The 11th says the scanner is busy (FR-014) |
| 11 | From Claude Code: `claude mcp add --transport http a11y-audit https://a11y.<domain>/mcp`, then ask it to scan the BAD page | Same findings as scenario 1 (US4, SC-006) |
| 12 | Keyboard only, then VoiceOver with Safari (macOS and iOS), through scenarios 1, 3 and 7 | Everything reachable and announced (SC-005) |
| 13 | CloudWatch Logs for the scans | One line per scan with host, outcome and timing; no path, query or markup (CR-009) |
| 14 | Scan 5 typical public pages and note the times | At least 9 in 10 under 20 seconds (SC-002) |
| 15 | After a month, Cost Explorer filtered by `project=a11y-audit` | Under $10 (SC-007) |

## 5. Demo

1. Open `https://a11y.<domain>/`.
2. Scan the W3C BAD "before" page. Walk through a failed criterion and its elements.
3. Point out "Needs human review" and "Not tested automatically": automated checks are only part of WCAG.
4. Switch to WCAG 2.1 AA and scan again; share the address.
5. In Claude Code, ask the agent to scan the same page and compare.

## Results

### Local scan times (T061, SC-002), 2026-12-11

Scanner run in-process on an Apple-silicon Mac (`Scanner.scan`, one new browser per scan, WCAG 2.2 AA), over a
home connection. Times include starting Chromium, loading the page and running axe.

| Page | Time | Outcome | Failures |
|---|---|---|---|
| https://example.com/ (first scan, cold Python and browser) | 6.6 s | completed | 0 |
| https://www.w3.org/WAI/ | 2.4 s | completed | 0 |
| https://www.gov.uk/ | 1.8 s | completed | 0 |
| https://en.wikipedia.org/wiki/Web_accessibility | 2.5 s | completed | 42 |
| https://github.com/ | 2.4 s | completed | 5 |

All 5 under 20 seconds, all loaded fully. In the arm64 container (read-only root, 2 GB, Docker on the same Mac),
the self-test scan of an inline page took 0.4 to 0.6 s, and the whole process, start to exit, 1.4 to 1.9 s.

The deployed function's cold start plus one scan is still to be measured after the first deploy (T061's second
half, with scenario 14). Nothing so far suggests that cold start plus scan can approach API Gateway's
29 seconds, so `ScanLimits.navigation_seconds` stays at 15.

### After the first deploy

To be filled in: scenarios 1 to 15 (T063 to T066), and the deployed cold start plus one scan.
