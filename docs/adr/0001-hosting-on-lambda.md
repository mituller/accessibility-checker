# ADR-0001: Host the MCP server on AWS Lambda (container image)

- **Status:** Accepted
- **Date:** 2026-12-09
- **Related:** [ADR-0002](0002-public-access-with-throttling.md) (public access with throttling; reserved concurrency 10, as amended), [ADR-0004](0004-lambda-web-adapter.md) (runtime adapter)

## Context

The server exists to demonstrate an accessibility-focused MCP server. It will be used rarely, mostly during demos and interviews, so idle cost matters more than latency. The `audit_url` tool runs axe-core in headless Chromium, which needs more memory and a larger package than a typical function.

Options considered:

| Option | Idle cost | Notes |
|---|---|---|
| ECS Fargate + Application Load Balancer | About $50–60/month (always-on task plus load balancer) | Comfortable for Chromium; pays for capacity nobody uses |
| Bedrock AgentCore Runtime | Billed by use | Managed MCP hosting and identity; newer service, more lock-in |
| **Lambda container image** | **Near $0 at demo traffic** | Pay per request; cold starts; 15-minute limit per request |

## Decision

Run the server on AWS Lambda, packaged as a container image (up to 10 GB, which fits Chromium and Playwright).

- Expose it through an API Gateway HTTP API, which provides throttling and a custom domain.
- Run FastMCP in stateless HTTP mode, so any Lambda instance can serve any request.
- Give the function 2–3 GB of memory (Lambda assigns CPU in proportion to memory) and a timeout of about 60 seconds.
- Cap reserved concurrency (for example 5) so a burst of traffic or abuse cannot run up a large bill.
- Add an AWS Budgets alarm at a low monthly amount.

## Consequences

- **Good:** close to zero cost when idle, no servers to patch, cost ceiling set by the concurrency cap.
- **Bad:** the first request after idle has a cold start of several seconds, longest for `audit_url`. This is acceptable for a demo; if it hurts a live demo, send one warm-up request beforehand rather than paying for provisioned concurrency.
- **Bad:** no in-memory state between requests, so features that need sessions or long-running tasks would need a separate store or an ADR revisiting this decision.
- **Revisit if:** usage becomes steady, audits regularly exceed the timeout, or a feature needs persistent connections.
