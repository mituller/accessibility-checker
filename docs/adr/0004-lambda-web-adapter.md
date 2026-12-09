# ADR-0004: Run FastMCP on Lambda with the AWS Lambda Web Adapter

- **Status:** Accepted
- **Date:** 2026-12-09
- **Related:** ADR-0001 (Lambda container image), ADR-0003 (FastMCP 4.x)

## Context

ADR-0001 hosts the server on Lambda as a container image behind an API Gateway HTTP API. FastMCP serves MCP over
HTTP as an ASGI web app (Starlette, run by uvicorn), and Lambda delivers each request as an event. Something has
to translate between the two.

The constitution (Principle VIII) keeps framework- and platform-specific code out of the domain, and the server
layer should stay thin.

Options considered:

| Option | Code in `src/` | Same image runs locally | Notes |
|---|---|---|---|
| **AWS Lambda Web Adapter (extension)** | None | Yes, it's an ordinary HTTP server | Maintained by AWS; one binary copied into `/opt/extensions/` |
| Mangum (ASGI adapter library) | A Lambda handler plus a dependency | No, it needs a Lambda emulator | Starts and stops the app's lifespan on every invocation |
| Zip package on the managed Python runtime | A handler | No | Doesn't fit the future Chromium-based audit tool (ADR-0001) |

## Decision

- Copy the AWS Lambda Web Adapter extension, pinned by image digest, into the container image.
- Start the normal entry point: `a11y-audit --transport http --host 0.0.0.0 --port 8080`.
- The adapter checks that the server is ready by waiting for the port to open (TCP readiness check).
- Run FastMCP's HTTP transport stateless and with JSON responses (`stateless_http=True`, `json_response=True`), so any
  copy can answer any request. API Gateway HTTP APIs buffer responses, so streaming would gain nothing.
- Set FastMCP's allowed hosts explicitly to the public host name, with strict Host and Origin checking turned on.
  FastMCP 4.2.8 leaves this check off by default, which would leave the public server without DNS-rebinding
  protection.

## Consequences

- **Good:** no Lambda-specific code in the package. The same image is tested in CI with `docker run`.
- **Good:** the allowed-hosts list turns on strict Host and Origin checking for the hosted server.
- **Bad:** one more component to keep current (the adapter image digest).
- **Bad:** no server-sent event streaming, so notifications during long tool calls aren't possible. That's
  acceptable for `get_criterion` (milliseconds). The future `audit_url` tool must either finish within the
  30-second limit or revisit this ADR.
- **Revisit if:** API Gateway or Lambda adds response streaming that MCP clients benefit from, or a tool needs
  server-to-client notifications.
