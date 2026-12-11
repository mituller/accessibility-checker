# Contract: Page and lookup over HTTP (003)

Two HTTP interactions: the browser loads the page, and the page calls the existing MCP endpoint. Both go through
the same API Gateway stage, limits and Lambda alias as feature 002 ([public-endpoint.md](../../002-lambda-deployment/contracts/public-endpoint.md)).

## `GET /` (new)

| Item | Value |
|---|---|
| Route | API Gateway `GET /` → the `live` alias. `/mcp` (ANY) is unchanged. Any other path still gets API Gateway's 404 |
| Query | `q` (optional): the search text, read by the page, never by the server (no logging) |
| Status | 200. 421 if the `Host` isn't allowed (feature 002). 503 with a plain-text message if the built page is missing from the image |
| `Content-Type` | `text/html; charset=utf-8` |
| `Content-Encoding` | `gzip` when the request's `Accept-Encoding` includes it |
| `Cache-Control` | `no-cache` |
| `ETag` | A strong ETag of the file. `If-None-Match` gets 304 |
| `Content-Security-Policy` | `default-src 'none'; script-src 'sha256-…'; style-src 'sha256-…'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'` (hashes computed at startup from the file) |
| Other headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`. No `Set-Cookie` |
| Body | One self-contained HTML document, with JS and CSS inlined. At most 120 KB gzip and 400 KB uncompressed |
| Log | One JSON line: `event: "page_request"`, `request_id`, `tool: "page"`, `status`, `latency_ms`. No query string |
| Metrics | EMF `Latency` and `Errors` with `tool = "page"`, in namespace `A11yAudit` |

A `HEAD` or `POST` to `/` gets API Gateway's 404, because the route is `GET` only.

## `POST /mcp` from the page (existing endpoint, new caller)

Request:

```http
POST /mcp
Content-Type: application/json
Accept: application/json, text/event-stream
Origin: https://a11y.<domain>

{"jsonrpc": "2.0", "id": <n>, "method": "tools/call",
 "params": {"name": "get_criterion", "arguments": {"query": "<text>"}}}
```

- The page trims leading and trailing white space before its empty and 200-character checks, as the tool does.
  It sends the text as typed.
- No `initialize`, and no session header. The server is stateless (feature 002, R1).
- `Origin` is accepted because `allowed_origins` includes `https://<host>` (research R3). Any other origin gets
  403.

How the page reads the response:

| Response | Page state |
|---|---|
| 200 with `result.structuredContent.outcome` | `found`, `obsolete`, `multiple` or `not_found` (data-model.md) |
| 200 with `result.isError: true` | `input_error`, with the tool's text. This shouldn't happen, because the page checks the limits first |
| 200 with a JSON-RPC `error` | `error` |
| 429 | Retry once after 2 s, then `busy` |
| 403, 421, other 4xx, 5xx, network failure, or no answer within 15 s | `error` |

## Changes on the server side

- `http_options()` adds `allowed_origins = ["https://<host>" for each allowed host]` when `A11Y_ALLOWED_HOSTS`
  is set.
- A `GET /` custom route in the server layer (`src/a11y_audit/server/page.py`). It reads the built file once at
  startup from `A11Y_WEB_DIR`, which is `/app/web` in the image.
- The service stack adds the `GET /` route. Stage limits, concurrency and alarms are unchanged.
