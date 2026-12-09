# ADR-0002: Public access with low throttling limits

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Once deployed (ADR-0001), the MCP server has a public URL, and anyone who finds it can call it. We need to decide
whether callers must sign in, and how to cap cost and abuse.

What the server exposes:

- Only read-only tools (constitution Principle VI). Today that is `get_criterion`, which returns public W3C text.
- No user data, no secrets, and nothing stored between requests.

So the risks of open access are cost and availability, not data exposure.

Expected traffic is 1 to 2 uses a day, mostly demos. One use is an MCP session: the client starts the session, lists
tools, sends a notification and calls a tool, sometimes more than once. That is 5 to 10 requests within a minute,
then nothing for hours.

Options considered:

| Option | Protects against | Cost and effort |
|---|---|---|
| **Public, with throttling** | Runaway cost (shared limits and a budget alarm) | Lowest; nothing to share with demo users |
| API key or bearer token | Strangers using the quota | Keys must be issued, shared with MCP clients and rotated |
| OAuth (the MCP specification's approach for remote servers) | Unknown callers | Most work; an identity provider and client setup |
| Public, plus AWS WAF per-IP rate rule | One caller using up the shared limits | About $5–7 a month before traffic, more than the server itself |

## Decision

The server is public, with no sign-in, and is protected by these limits:

| Setting | Value | Reason |
|---|---|---|
| API Gateway throttling (default route, whole API) | Rate 1 request per second, burst 10 | Far above real use; a burst of 10 lets a full MCP session through |
| Lambda reserved concurrency | 2 | Lookups take milliseconds, so one instance almost always suffices; two covers overlap. Replaces the example value of 5 in ADR-0001 |
| AWS Budgets monthly alarm | $5, email alert | Early warning of unusual use (constitution Principle VII) |
| AWS WAF | Not used | Not worth its fixed cost at this traffic |

Requests over the API Gateway limit get HTTP 429 before Lambda runs.

## Consequences

- **Good:** no keys or accounts to manage; anyone can try the demo.
- **Good:** normal use costs effectively nothing: a few hundred requests a month are far inside the Lambda free tier,
  and API Gateway charges about $1 per million requests.
- **Good:** the worst case is capped. Someone sending 1 request a second all month is about 2.6 million requests,
  roughly $5 a month at standard AWS prices (December 2026), and the budget alarm reports it.
- **Bad:** the limits are shared. A caller deliberately sending a request every second could block other callers,
  including a live demo, until they stop. Accepted as unlikely at this traffic. The fix, if it happens, is the WAF
  per-IP rule above.
- **Bad:** a budget alarm only warns. Stopping spend means disabling the API or setting concurrency to 0 by hand.
- **Bad:** with hours between uses, most sessions start cold and the first request takes a few seconds longer
  (already accepted in ADR-0001). Send one request before a live demo.

## Revisit if

- A tool that is slow or costly per call arrives, such as `audit_url` (headless Chromium, several seconds per call).
  Its cost at these limits must be recalculated, and it may need its own lower limit or sign-in.
- A tool returns anything that isn't public, or stores data.
- Real traffic approaches the limits, or the budget alarm fires.
