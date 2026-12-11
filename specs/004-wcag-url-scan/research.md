# Research: Scan a Web Page for WCAG Failures

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-11

Versions were checked on 2026-12-11 against PyPI and npm.

## R1. Where the scan runs

**Decision**: In the existing Lambda function, in the same container image. The image gains Chromium's headless
shell, installed by Playwright for Linux arm64. Memory goes from 1024 MB to 2048 MB. The Lambda timeout stays at
28 seconds and the API Gateway integration at 29 seconds; a scan has a 25-second budget (FR-012).

The budget counts from when the request reached the function, not from when the scan started, and API Gateway's
29 seconds also include a cold start. After a quiet period the image (with Chromium) may take several seconds to
start, so the scanner reads the time already spent and gives the browser only what is left of the 25 seconds; if
too little is left to load a page, it stops with `timed_out`. Cold start plus scan is measured before release
(tasks T061), and `navigation_seconds` is lowered if needed.

**Rationale**: No new service, no new deployment path, and the existing alias rollback covers the scanner
(Principle VIII). At demo scale the extra memory costs cents (R12). A browser is launched per scan, not at start-up,
so `get_criterion` calls and cold starts don't pay for it.

**Alternatives considered**:

- **A separate scanner function** with no permissions at all, invoked by the server. Better isolation from the
  server process, but a second function, image command, IAM grant and deploy check. The gain is small, because the
  server's own role is already minimal (R3). Rejected for now; revisit if the role grows.
- **Fargate or a long-running container.** Doesn't scale to zero (Principle VII). Rejected.
- **A hosted scanning API.** Sends visitors' addresses to a third party and costs per scan. Rejected.

## R2. The checking engine

**Decision**: axe-core 4.14.1 (MPL-2.0), run in Chromium through Playwright for Python 1.66.0. The minified
`axe.min.js` is vendored into `src/a11y_audit/data/axe/` with a manifest recording its npm source URL, version,
licence and SHA-256, like the WCAG data. The server checks the hash at start-up and refuses to start if it differs.
A test also records axe's rule list (`axe.getRules()`) in `rules.json` beside it, so the criterion mapping (R5) can
be tested without a browser.

**Rationale**: The constitution names axe-core in headless Chromium through Playwright. Playwright 1.66.0 ships a
`manylinux_2_17_aarch64` wheel and supports Chromium on Debian 12 arm64, which the image uses. Vendoring keeps the
engine fixed per release and works offline, and the hash check catches a corrupted or swapped file.

**Alternatives considered**:

- **`axe-playwright-python`** (bundles its own axe). Pins axe to that package's release cadence. Rejected.
- **Downloading axe at image build time.** The tests would need network access or a second copy. Rejected.
- **Lighthouse or Pa11y.** Both wrap axe or similar rules and need Node at run time. Rejected.

## R3. Network safety: an egress proxy in the process (FR-011, FR-012, CR-007)

**Decision**: Each scan starts a small asyncio HTTP proxy on `127.0.0.1` and launches Chromium with
`--proxy-server=http://127.0.0.1:<port>` and `--proxy-bypass-list=<-loopback>`, so every request the page makes
goes through the proxy, including loopback, redirects, subresources, frames and WebSockets. For each connection the
proxy:

1. accepts only `http` and `https` on ports 80 and 443 (`CONNECT host:443` for https, absolute-form requests for
   http);
2. resolves the host itself and refuses the connection if **any** address is not globally routable (Python's
   `ipaddress` `is_global` is false: loopback, private, link-local including `169.254.169.254`, carrier-grade NAT,
   multicast, reserved, IPv4-mapped IPv6 of those);
3. connects to the address it just checked, so a second DNS answer can't change it (no DNS rebinding);
4. counts bytes in both directions across all connections and closes everything when the scan passes 10 MB.

Before launching the browser, the server runs the same check on the address entered, so a refused address is
reported at once and nothing is fetched (FR-011, SC-004). The browser follows up to 5 redirects for the page itself;
each one is a new request through the proxy, so the check repeats after every redirect.

Chromium also runs with WebRTC limited to proxied connections
(`--force-webrtc-ip-handling-policy=disable_non_proxied_udp`), service workers blocked, downloads refused, and a
fresh profile in `/tmp` that is deleted after the scan.

**Sandbox**: Lambda has no user namespaces, so Chromium must run with `--no-sandbox`. The page's code then runs
without Chromium's process sandbox. Mitigations: Chromium is launched with a scrubbed environment (no AWS
credentials, no Lambda runtime variables); the function role can only write its logs and update one DynamoDB item
(R6); the browser and its profile live only for one scan. A renderer exploit could still reach the function's
network directly, skipping the proxy. ADR-0007 records this as accepted risk for a public demo, with a separate
permission-less scanner function as the next step if the risk changes.

**Rationale**: Checking URLs in a request hook (`page.route`) can't stop DNS rebinding, because Chromium resolves
the name again itself, and it misses some traffic. A proxy that resolves and connects itself is the usual SSRF
defence and puts the size limit in the same place.

**Alternatives considered**:

- **`page.route` checks.** Rebinding gap and partial coverage. Rejected.
- **Fetching every request in Python and fulfilling it into the browser.** Full control, but reimplements HTTP
  caching, streaming and WebSockets. Rejected.
- **A VPC with a NAT and network ACLs.** A NAT gateway costs about $32 a month. Rejected (SC-007).

## R4. Loading the page

**Decision**: A new browser context per scan at 1280 × 800 pixels, English (US) locale, no stored state. The
user-agent is Chromium's, with ` a11y-audit-scanner (+https://a11y.<domain>/)` appended so site owners can see who
visited. Navigation waits for the `load` event for up to 15 seconds, then up to 2 seconds more for the network to
go quiet. If `load` doesn't come but the document has been parsed, the page is scanned anyway and the result says
it didn't finish loading. Nothing is clicked, typed or dismissed.

A response with status 400 or above, or a content type other than HTML (`text/html` or `application/xhtml+xml`),
stops the scan with an error and nothing is checked (spec edge cases).

**Rationale**: Scanning after scripts run is what a visitor sees (FR-002). The 15 + 2 + up to 6 seconds of checks
stays inside the 25-second budget.

## R5. From axe results to success criteria (FR-003, FR-005, FR-009, FR-018)

**Decision**: axe tags each rule with criteria as `wcagPGC…`: principle digit, guideline digit, criterion digits.
`wcag111` is 1.1.1 and `wcag1411` is 1.4.11 (principles are 1–4 and guidelines 1–5, so the split is unambiguous).
Level tags (`wcag2a`, `wcag21aa` …) are ignored; version and level come from the bundled WCAG data.

For the chosen target (criteria whose `versions` include the chosen version and whose level is A, or A or AA):

| Criterion outcome | When |
|---|---|
| failed | Any rule mapped to it has a violation |
| needs human review | No violation, and any rule mapped to it is "incomplete" |
| no automated failures found | A rule mapped to it ran and passed or didn't apply, with no violation or incomplete |
| not tested automatically | No axe rule maps to it |
| obsolete | It is obsolete (4.1.1 Parsing); any results mapped to it are not failures |

Each criterion is in exactly one row (FR-005). Its findings keep their own label: violations are "automated";
incomplete items are "partially automated, needs human review" (FR-006).

Rules tagged `best-practice` with no criterion tag go to the best-practice section (FR-018). Rules tagged
`experimental` are not run. A data-layer test checks that every criterion tag in `rules.json` names a criterion in
the bundled data (Principle V).

**Rationale**: The bundled data already has versions and levels; using it keeps one source of truth, and the
mapping is mechanical and testable.

## R6. The shared limit of 10 scans a minute (FR-014; clarified 2026-12-11)

**Decision**: One DynamoDB item holds the start times of the last 10 scans. Before a scan, the server reads it,
drops times older than 60 seconds, and writes it back with the new time only if fewer than 10 remain, using a
conditional write on a version number. A lost race retries once. If the item says 10, the answer is `busy`.
On-demand billing, one table, an expiry attribute. The role may only call `GetItem` and `PutItem` on that table.
Only scans that pass the address check count. If DynamoDB is unreachable, the scan is refused as a server
problem: failing open could run up cost.

Locally (stdio, or HTTP without the table name set), the same limit is kept in memory.

**Daily cap (FR-014a, added 2026-12-11)**: the same item also holds the UTC day and a count of scans started that
day; at 100 the answer is `busy` with a message saying when the count resets. It costs nothing extra (same item,
same two calls) and bounds the worst case at about 3,000 scans a month: roughly $0.40 to $2 of function time,
instead of $60 to $290 with the minute's limit alone.

**Rationale**: Scans and lookups share `/mcp`, so API Gateway can't limit scans separately. A Lambda concurrency
limit caps parallel scans, not scans a minute. An exact rolling window needs shared state, and one DynamoDB item is
the smallest such store (Principle VIII, ADR-0008). Cost is well under a cent a month.

**Alternatives considered**:

- **Reserved concurrency on a scanner function.** Limits scans at once, not per minute. Rejected.
- **A per-instance counter.** Each Lambda copy would allow 10. Rejected.
- **A fixed one-minute counter.** Allows up to 20 in 60 seconds across a minute boundary. Rejected.
- **AWS WAF.** Per-IP rules aren't wanted yet (clarified) and cost $5–7 a month. Rejected.

## R7. The `scan_page` tool (FR-015)

**Decision**: A new MCP tool, `scan_page`, with inputs `url` (1–2,000 characters after trimming), `wcag_version`
(`"2.0"`, `"2.1"` or `"2.2"`, default `"2.2"`) and `level` (`"A"` or `"AA"`, default `"AA"`). It returns structured
content with an `outcome` of `completed`, `refused`, `failed` or `busy`, a `message` in words, and on completion the
criteria, best practices and summary ([contracts/scan_page.md](contracts/scan_page.md)). Empty or too-long input is
a tool error, as with `get_criterion`. Each list of findings holds at most 20, with a total count. Responses stay
well under Lambda's 6 MB limit (about 1 MB at worst).

The page calls this tool, exactly as an agent would, so their results are the same (SC-006).

## R8. The page (FR-001, FR-019; CR-002)

**Decision**: The feature-003 web stack, restored from commit `a24f524` and adapted: TypeScript, React, Tailwind CSS
and shadcn/ui, built by Vite into one self-contained `index.html`, served by the same function at `GET /` with a
hash-based Content Security Policy, and checked in CI by a `web` job (lint, type check, Vitest, build, Playwright
with axe in Chromium, Firefox, WebKit and Edge). Versions as in 003's research R4. This needs constitution v1.2.0
and ADR-0006 again (both reverted with 003).

The page address is `/?url=<address>&version=<2.0|2.1|2.2>&level=<A|AA>`. A new scan pushes a history entry;
opening the address runs the scan; back and forward re-run scans (FR-019). The browser waits up to 30 seconds for
the answer.

**Rationale**: The owner's stack, already proven accessible in 003's tests. One file keeps a page load to one
request, and serving it from the same function keeps page and tool in one release.

## R9. Logs and metrics (CR-009)

**Decision**: The existing middleware gives the scan tool latency and error metrics. Each scan logs one line with
request ID, tool, outcome, reason, latency, bytes loaded, counts, and the scanned **host name** only: no path, query,
page title or markup. Refused addresses log the reason, not the address.

## R10. Deploy check

**Decision**: The tool check stays as it is, plus `scan_page` in the tool listing. The page check opens
`https://a11y.<domain>/?url=https://a11y.<domain>/` in Chromium and waits for the results heading, so it proves the
page, the tool, Chromium in Lambda and the proxy in one step. It uses one of the 10 scans a minute. Rollback reruns
it only if the previous version has the scanner, as in 003.

## R11. Testing

**Decision**:

- **Unit**: address checks with a fake resolver (every blocked range, IPv6, mapped addresses, redirects), the proxy
  against local echo servers, the limiter with a fake store and clock, the axe-to-criterion mapping, result
  building and summaries.
- **Data layer**: `rules.json` against the bundled WCAG data; the axe manifest hash.
- **Contract**: `scan_page` through an in-memory MCP client: schemas, every outcome, defaults, limits.
- **Accuracy (SC-001)**: at least 5 test pages in `tests/fixtures/scan_pages/`, each with an `expected.json` of its
  documented automated failures, scanned for real. Loopback is allowed only through a test-only policy object passed
  to `create_app`; no setting or environment variable turns it on.
- **Container**: the image runs `a11y-audit --self-test` (scans an inline page with `page.set_content`, no network)
  to prove Chromium and axe work in the image.
- **Web**: Vitest for components; Playwright with axe for every page state, with `/mcp` mocked; one real scan of a
  local fixture through a dev-only `--allow-loopback-scans` flag, which the server refuses when
  `AWS_LAMBDA_FUNCTION_NAME` is set.
- **CI**: the `check` job installs Chromium's headless shell for Python Playwright; the `web` job returns.

## R12. Cost (SC-007)

At 500 scans a month of about 15 seconds at 2 GB: 15,000 GB-seconds, about $0.20 on arm64. DynamoDB on-demand: about
1,000 requests, under $0.01. The larger image (about 700 MB) adds about $0.07 a month of ECR storage. The existing
budget alarm stays. Total stays well under $10.
