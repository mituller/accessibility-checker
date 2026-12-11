# ADR-0006: Web frontend with React, Tailwind and shadcn/ui, served as one file by the server

- **Status:** Accepted
- **Date:** 2026-12-11
- **Related:** ADR-0001 (Lambda hosting), ADR-0002 (public access with throttling), ADR-0004 (Lambda Web Adapter),
  ADR-0007 (scanning in Lambda), feature 004 (`specs/004-wcag-url-scan/`)
- **History:** first accepted for feature 003, a criterion lookup page, which was reverted the same day because it
  wasn't the page the project needed. Restored for feature 004, the scanner page, with the same stack and serving

## Context

Feature 004 adds a public web page that scans a web page against WCAG and lists what fails, so people without an
MCP client can use the scanner. The owner chose the interface stack: React, Tailwind CSS and shadcn/ui. The constitution's technology
constraints named only Python, because there was no frontend before, so the stack needs a record and a
constitution amendment (v1.2.0).

The page must give the same findings as the `scan_page` tool (FR-015, SC-006), be released and rolled back together
with the server, and stay within the public limit of 1 request a second with bursts of 10 (ADR-0002).

## Decision

- **Stack:** TypeScript 6.0 with React 19, built with Vite 8. Tailwind CSS 4 for styling and shadcn/ui components on
  Radix, with lucide icons. Tests use Vitest with Testing Library and axe-core, and Playwright with
  @axe-core/playwright. Versions are pinned in `web/package-lock.json` (feature 003 research R4, kept by feature 004 research R8).
- **One file:** Vite and vite-plugin-singlefile build one self-contained `index.html`, with its JS and CSS inlined.
  A page load is a single request against the shared limit.
- **Served by the same function:** the image's first stage builds the page. The server serves it at `GET /` from
  `A11Y_WEB_DIR`, and API Gateway gets one more route, `GET /`, to the same `live` alias. Page and server are one
  Lambda version, so the existing alias rollback covers both (feature 003 research R1).
- **No new API:** the browser sends one JSON-RPC `tools/call scan_page` to `/mcp` and reads `structuredContent`.
  The page holds no WCAG data and no checking rules, only the input limits.
- **Browser origin:** when `A11Y_ALLOWED_HOSTS` is set, the server also allows `https://<host>` as an origin.
  FastMCP's same-origin check compares the browser's `https` origin with the `http` scheme it sees behind the Lambda
  Web Adapter, so without this every browser call got 403. Other origins are still refused (feature 003 research R3).
- **Headers:** a strict Content Security Policy with SHA-256 hashes of the inline script and style, computed at
  startup from the file. `Cache-Control: no-cache` with an ETag, so a rollback shows at once. No cookies (feature 003 research R8).
- **Deploy check:** after the tool check, the deploy opens the live page in headless Chromium and scans the page's
  own address. If either check fails, the release rolls back (feature 004 research R10).

## Consequences

- **Good:** no new service, bucket, CDN, certificate or DNS record (Principle VIII). The page's findings are the
  tool's findings by construction.
- **Good:** page and server can't drift apart in production. One version, one rollback.
- **Bad:** a second toolchain (Node and npm) to keep current, and a second CI job. It runs on x64, because Microsoft
  Edge isn't available for Linux on ARM.
- **Bad:** no CDN caching. Every page load reaches the function and counts against the shared limit.
- **Bad:** eslint-plugin-jsx-a11y 6.10.2 declares ESLint ≤ 9 as its peer. Its rules work on ESLint 10 (checked), so
  an npm `overrides` entry accepts the peer range until the plugin declares ESLint 10.
- **Revisit if:** the busy message becomes common for page visitors, the page needs more than one route, or traffic
  justifies a CDN (S3 and CloudFront were rejected for now, feature 003 research R1).
