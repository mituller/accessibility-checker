# Contract: Public MCP Endpoint

**Feature**: [../spec.md](../spec.md) | **Research**: [R1](../research.md#r1-how-fastmcp-runs-inside-lambda), [R3](../research.md#r3-public-front-door-limits-and-timeouts)

## Address

`https://<subdomain>.<domain>/mcp`. The domain is supplied at deployment, and `<subdomain>` defaults to `a11y`.
This is the only public endpoint.

## Transport

MCP Streamable HTTP, stateless, with JSON responses:

- `POST /mcp` carries JSON-RPC requests. Clients send `Accept: application/json, text/event-stream` and
  `Content-Type: application/json`, and get `application/json` back.
- The server keeps no session between requests. A client may send an `Mcp-Session-Id` header, and the server
  does not depend on it.
- `GET /mcp` (standalone server-sent event stream) is not offered. Clients get `405 Method Not Allowed`.

## Tools

The same as a local run. `tools/list` returns exactly `get_criterion`, with the description, input schema, output
schema and annotations defined in [feature 001's contract](../../001-wcag-criterion-lookup/contracts/get_criterion.md).
Results, including `isError` results for invalid input, are identical to a local run (SC-001).

## HTTP-level answers

These come from API Gateway or the host check, before or around the MCP layer. Each body states what happened in
words (CR-001).

| Situation | Status | Body | Server runs? | Counts toward limits | Server-error alert |
|---|---|---|---|---|---|
| Within limits, valid MCP request | 200 | JSON-RPC response | yes | yes | no |
| Over the rate or burst limit, or the service is offline | 429 | `{"message":"Too Many Requests"}` | no | n/a | no |
| Path other than `/mcp` | 404 | `{"message":"Not Found"}` | no | yes | no |
| `Host` header not the public host (reached only by bypassing API Gateway, which isn't possible) | 421 | `Misdirected Request` | no (FastMCP middleware) | yes | no |
| Request body over the API Gateway limit (10 MB) | 413 | `{"message":"Request Entity Too Large"}` | no | yes | no |
| Function failed to start (for example a data-hash mismatch), crashed or timed out after 28 s | 500 or 503 | `{"message":"Internal Server Error"}` or `{"message":"Service Unavailable"}` | partly | yes | **yes** |
| Plain `http://` | Connection refused (no listener on port 80) | none | no | no | no |

## Timing

| Case | Target | Source |
|---|---|---|
| First answer after idle (cold start) | ≤ 10 s | SC-002 |
| Later answers in the same session | ≤ 1 s | SC-002 |
| Longest a request can run | 29 s at API Gateway (the function stops itself at 28 s) | FR-010 |

## What is recorded per request

- **No per-request access log.** API Gateway counts requests by status in its metrics (`Count`, `4xx`, `5xx`),
  which keep no data about callers. No IP address, user agent or request body is stored anywhere.
- **Function log:** one `tool_call` JSON line per tool call (feature 001 format, plus the `invalid_input` outcome).
  The query text is never recorded.
- **Retention:** logs are deleted after 30 days. Metrics follow CloudWatch's fixed retention and contain only
  counts and timings.
