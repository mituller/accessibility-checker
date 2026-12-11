# Research: Criterion Lookup Web Page (003)

Each decision lists what was chosen, why, and what else was considered. Versions were checked against the npm
and PyPI registries on 2026-12-11.

## R1. Where the page is served from

**Decision**: The page is a single static HTML file, built into the server's container image and served by the
same function at `GET /`. API Gateway gets one more route, `GET /`, to the same `live` alias. `/mcp` is unchanged.

**Rationale**:

- **FR-015 comes for free.** The page and the server are in one image, so they are one Lambda version. The
  existing rollback (pointing `live` back to the previous version) restores both together. Nothing new has to be
  versioned.
- **Simplest design (Principle VIII).** There's no new bucket, CDN, certificate or DNS record, and no change to
  the custom domain.
- **Cost stays capped (SC-006).** A page load is one request, under the same stage limits and the same alarms
  and budget.
- **Same origin.** The page calls `/mcp` on its own address, so no CORS is needed.

**Alternatives considered**:

- **S3 and CloudFront in front of both.** Fast and cacheable, but the page would get its own versions and its
  own rollback (against FR-015). It also adds a distribution, a second certificate path, and an origin split
  for `/mcp`. Rejected for now. It can come later if traffic grows.
- **Separate assets (an HTML file plus JS and CSS files).** That makes 3 to 4 requests per page load against a
  limit of 1 a second, with bursts of 10, so several visitors at once could get "busy". A single file costs 1
  request. Rejected.

## R2. How the page gets answers (FR-014)

**Decision**: The browser calls the existing MCP endpoint directly: one `POST /mcp` with a JSON-RPC
`tools/call` for `get_criterion`, and reads `result.structuredContent`. No new server endpoint is added.

**Rationale**:

- The answers are, by construction, the tool's answers (FR-014). No matching logic or WCAG data goes to the
  browser.
- The server runs in stateless JSON mode (feature 002, R1). A `tools/call` works without `initialize` and
  without a session, so one lookup is one request. This was confirmed with a live server.

**Alternatives considered**:

- **A REST endpoint such as `/api/criterion?q=`.** It would be a second interface to test and keep in step,
  with no benefit at this size. Rejected.
- **The MCP TypeScript SDK in the browser.** It's heavy for one call, and it sends `initialize` first, which
  doubles the requests against the limit. Rejected.

## R3. Browser origin check on `/mcp` (found during research)

**Decision**: When `A11Y_ALLOWED_HOSTS` is set, the server also passes `allowed_origins` with
`https://<host>` for each allowed host.

**Rationale**: FastMCP 4.2.8's host and origin guard refused every browser call to `/mcp` with 403, even from
the same address. Its same-origin check builds the server's own origin from the request scheme. Behind the Lambda
Web Adapter that scheme is `http`, while the browser sends `Origin: https://…`, so the two never match. Tested
locally:

| Request | Before the change | With `allowed_origins=["https://a11y.example.com"]` |
|---|---|---|
| Origin `https://a11y.example.com` | 403 | 200 |
| Origin `https://evil.example.com` | 403 | 403 |
| No Origin (MCP clients, curl) | 200 | 200 |

Other sites stay blocked, so the DNS-rebinding protection from feature 002 (R2 there) is kept.

**Alternatives considered**:

- **Turning origin checks off.** That weakens feature 002's protection. Rejected.
- **Wildcard origins.** Same problem. Rejected.

## R4. Frontend stack and versions

**Decision**: TypeScript with React, built with Vite. Tailwind CSS for styling, and shadcn/ui components, which
are built on Radix primitives. Lucide icons, the shadcn default. These are the owner's chosen stack, recorded in
ADR-0006. Pinned with `package-lock.json`:

| Package | Version | Note |
|---|---|---|
| react, react-dom | 19.3.1 | |
| typescript | 6.0.3 | typescript-eslint 8.75 supports TypeScript < 6.1. Not 7.0 yet |
| vite | 8.4.2 | |
| @vitejs/plugin-react | 6.3.1 | |
| tailwindcss, @tailwindcss/vite | 4.3.5 | |
| shadcn (CLI) | 4.24.1 | Copies component source into `web/src/components/ui/` |
| radix-ui | 1.8.4 | Through shadcn components |
| lucide-react | 1.90.0 | Icons. Decorative where a word label is present (FR-007) |
| vite-plugin-singlefile | 2.3.4 | Inlines JS and CSS into `index.html` (R1) |
| vitest | 5.1.2 | Unit and component tests |
| @testing-library/react, user-event | 16.3.3, 14.6.15 | |
| jsdom | 31.2.0 | |
| axe-core | 4.14.1 | Component-level checks in Vitest |
| @playwright/test | 1.66.0 | End-to-end tests and the deploy page check |
| @axe-core/playwright | 4.14.1 | Page-state scans (SC-002) |
| eslint, typescript-eslint, eslint-plugin-jsx-a11y | 10.16.0, 8.75.0, 6.10.2 | Lint, including JSX accessibility rules |
| cn | 0.5.2 | Class-name merging for shadcn components. shadcn 4.24 uses it in place of clsx and tailwind-merge |

Node 22 LTS, which CI already installs for the CDK. npm, as the CDK already uses.

**Rationale**: This is the owner's stated stack. shadcn components are copied source, not a dependency, so their
markup can be fixed where needed for WCAG 2.2 AA. Radix handles focus and ARIA for interactive pieces.

**Alternatives considered**:

- **vitest-axe.** Last published January 2025. Rejected: a small helper calls `axe-core` directly instead.
- **TypeScript 7.0.** typescript-eslint doesn't support it yet. Deferred.

**Found during implementation**: eslint-plugin-jsx-a11y 6.10.2 declares support for ESLint 9 at most, and ESLint 9
is deprecated. Its rules were run against ESLint 10 and work. `web/package.json` uses an npm `overrides` entry so it
installs with ESLint 10. Remove the override when the plugin declares ESLint 10 support.

## R5. Showing W3C text without changing words (CR-003)

**Decision**: The page shows the tool's `text` field as written. The only change is formatting: blank-line
separated blocks become paragraphs, and lines starting with `- ` become list items. Notes, defined terms and the
Understanding link come from their own fields. Nothing is ever rewritten.

**Rationale**: The tool already returns W3C text with list items as `- ` lines (for example 1.4.3's three
exceptions). Principle II allows conversion that changes formatting only. A test compares the page's visible text
with the tool's text for all 87 criteria (SC-001).

## R6. Page states, retries and input checks

**Decision**:

- **A small state machine** drives the page (data-model.md): idle, working, found, obsolete, several matches,
  not found, input error, busy and error.
- **Empty and over-200-character searches** are caught in the browser, without a request, using the tool's own
  wording. That keeps the shared limit for real lookups. These are input limits, not matching rules, so
  FR-014 holds.
- **A 429 is retried once** after 2 seconds (FR-012). A second 429 shows the busy warning with a Try again button.
  Other failures show the error message with a Try again button, and are not retried.
- **"Working…" appears** after 1 second (SC-004), so quick answers don't flash.
- **Every request has a 15-second timeout.** A cold start takes about 3 seconds (feature 002 measured 2.8 s).

## R7. Addresses, history and title (FR-009)

**Decision**: A search is `/?q=<input>`. Each search pushes a history entry, and back and forward re-run it. The
page title is `<number> <name> – WCAG lookup` for a criterion, `Search: <input> – WCAG lookup` for other
outcomes, and `WCAG lookup` when empty. There is only one route, `/`, so API Gateway needs only `GET /`.

**Alternatives considered**:

- **Paths such as `/c/1.4.3`.** They need a catch-all route on API Gateway. Rejected for one route.
- **Hash addresses (`/#1.4.3`).** They work, but a query string is clearer to share. Rejected.

## R8. Response headers and caching

**Decision**: `GET /` returns:

- `text/html; charset=utf-8`, gzip-compressed when the browser accepts it.
- `Cache-Control: no-cache` with an `ETag`. Browsers revalidate, so a rollback shows at once.
- A strict Content Security Policy: `default-src 'none'`. Scripts and styles are allowed by their SHA-256
  hashes, which the server computes from the file at startup. `connect-src 'self'`, `img-src 'self' data:`,
  `base-uri 'none'`, `form-action 'self'`, `frame-ancestors 'none'`.
- `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`.

No cookies are set (FR-013).

**Rationale**: The single inline file needs hashes rather than `'unsafe-inline'`. Computing them at startup can't
drift from the built file. React sets inline styles through the DOM's style properties, which CSP doesn't block.

## R9. Deploy check through the page (FR-015)

**Decision**: After the existing tool check passes, `deploy.py` runs a page check:

- A Playwright test in headless Chromium opens `https://a11y.<domain>/?q=1.4.3`.
- It waits for the heading "1.4.3 Contrast (Minimum)" and the W3C text.
- It retries like the tool check.

If the page check fails, the deploy rolls back as it does today (exit 1), and both checks run again against the
previous version. The deploy job installs Chromium for Playwright. A page check costs 2 requests: the page and
one lookup.

**Rationale**: It looks up 1.4.3 through the page as a visitor would, as clarified. The checks are still one pass
that rolls back one version.

**Alternatives considered**:

- **Fetching the HTML only and checking for a marker.** It wouldn't catch a page whose script fails. Rejected.
- **Python Playwright.** A second Playwright install beside the web project's. Rejected.

## R10. Observability for the page route (CR-009)

**Decision**: The `GET /` handler writes a JSON log line (`event: "page_request"`, request ID, `tool: "page"`, status, latency)
and the same EMF metrics as tools (`Latency`, `Errors`), with `tool` set to `page`. It logs no query string.
Errors count toward the existing server-error alarm through the overall `Errors` metric.

## R11. Constitution's technology constraints

**Decision**:

- ADR-0006 records the frontend stack and the single-file serving.
- A MINOR constitution amendment (1.1.0 → 1.2.0) adds a line to Technology Constraints: "Web frontend:
  TypeScript, React, Tailwind CSS and shadcn/ui, built with Vite, pinned with `package-lock.json` (ADR-0006)."
  It's done with `/speckit-constitution` as a task.
- The CI order gains web lint, type check and tests beside the Python ones.

**Rationale**: The constraints name only Python, because there was no frontend before. The frontend holds no
domain logic (FR-014), so Principle VIII's "domain logic is plain Python" still holds.
