# Contract: the scanner page over HTTP

**Feature**: [spec.md](../spec.md) | Research: [R8](../research.md#r8-the-page-fr-001-fr-019-cr-002)

Restores feature 003's serving design (commit `a24f524`, `src/a11y_audit/server/page.py`), unchanged except where
noted.

## `GET /` (any query string)

| | |
|---|---|
| Status | 200 with the built page; 503 plain text "The page is not built." if `A11Y_WEB_DIR` has no `index.html` |
| Content-Type | `text/html; charset=utf-8` |
| Caching | `Cache-Control: no-cache` and an `ETag`; `If-None-Match` → 304 |
| Compression | gzip when accepted |
| CSP | `default-src 'none'; script-src 'sha256-…'; style-src 'sha256-…'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'` |
| Other headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` |
| Log | one line, `tool: "page"`, status and latency; never the query string (it contains the scanned address) |

The query string is read only by the page's script.

## `POST /mcp` from the page

One JSON-RPC `tools/call` of `scan_page`, no `initialize` (stateless server, as in 003). When
`A11Y_ALLOWED_HOSTS` is set, `https://<host>` is an allowed origin; other origins get 403.

## API Gateway

Routes: `ANY /mcp` and `GET /`, both to the `live` alias. Nothing else.

## Test IDs

PG-01 to PG-07 as in feature 003 (serve, headers, caching, compression, missing build, log without the query
string, host check), restored.
