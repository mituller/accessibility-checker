# ADR-0006: Web frontend with React, Tailwind and shadcn/ui, served as one file by the server

- **Status:** Accepted
- **Date:** 2026-12-11
- **Related:** ADR-0001 (Lambda hosting), ADR-0002 (public access with throttling), ADR-0004 (Lambda Web Adapter),
  feature 003 (`specs/003-lookup-web-frontend/`)

## Context

Feature 003 adds a public web page for looking up WCAG success criteria, so people without an MCP client can use
the lookup. The owner chose the interface stack: React, Tailwind CSS and shadcn/ui. The constitution's technology
constraints named only Python, because there was no frontend before, so the stack needs a record and a
constitution amendment (v1.2.0).

The page must give the same answers as the `get_criterion` tool (FR-014), be released and rolled back together with
the server (FR-015), and stay within the public limit of 1 request a second with bursts of 10 (ADR-0002).

## Decision

- **Stack:** TypeScript 6.0 with React 19, built with Vite 8. Tailwind CSS 4 for styling and shadcn/ui components on
  Radix, with lucide icons. Tests use Vitest with Testing Library and axe-core, and Playwright with
  @axe-core/playwright. Versions are pinned in `web/package-lock.json` (research R4).
- **One file:** Vite and vite-plugin-singlefile build one self-contained `index.html`, with its JS and CSS inlined.
  A page load is a single request against the shared limit.
- **Served by the same function:** the image's first stage builds the page. The server serves it at `GET /` from
  `A11Y_WEB_DIR`, and API Gateway gets one more route, `GET /`, to the same `live` alias. Page and server are one
  Lambda version, so the existing alias rollback covers both (R1).
- **No new API:** the browser sends one JSON-RPC `tools/call get_criterion` to `/mcp` and reads
  `structuredContent`. The page holds no WCAG data and no matching rules, only the input limits (R2, R6).
- **Browser origin:** when `A11Y_ALLOWED_HOSTS` is set, the server also allows `https://<host>` as an origin.
  FastMCP's same-origin check compares the browser's `https` origin with the `http` scheme it sees behind the Lambda
  Web Adapter, so without this every browser call got 403. Other origins are still refused (R3).
- **Headers:** a strict Content Security Policy with SHA-256 hashes of the inline script and style, computed at
  startup from the file. `Cache-Control: no-cache` with an ETag, so a rollback shows at once. No cookies (R8).
- **Deploy check:** after the tool check, the deploy opens the live page in headless Chromium and looks up 1.4.3. If
  either check fails, the release rolls back (R9).

## Consequences

- **Good:** no new service, bucket, CDN, certificate or DNS record (Principle VIII). The page's answers are the
  tool's answers by construction.
- **Good:** page and server can't drift apart in production. One version, one rollback.
- **Bad:** a second toolchain (Node and npm) to keep current, and a second CI job. It runs on x64, because Microsoft
  Edge isn't available for Linux on ARM.
- **Bad:** no CDN caching. Every page load reaches the function and counts against the shared limit.
- **Bad:** eslint-plugin-jsx-a11y 6.10.2 declares ESLint ≤ 9 as its peer. Its rules work on ESLint 10 (checked), so
  an npm `overrides` entry accepts the peer range until the plugin declares ESLint 10.
- **Revisit if:** the busy message becomes common for page visitors, the page needs more than one route, or traffic
  justifies a CDN (S3 and CloudFront were rejected for now, R1).
