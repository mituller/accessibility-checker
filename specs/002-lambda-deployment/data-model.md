# Data Model: Deploy the MCP Server to AWS

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

This feature stores no application data. The "entities" are deployment inputs, fixed limits and AWS resources
defined in `infra/`. This file gives their fields and rules; the code is the source of truth once written.

## DeployConfig

Inputs for one deployment, built by `infra/a11y_infra/config.py` from CDK context (`-c key=value`) or the
environment variables listed in [contracts/deployment-config.md](contracts/deployment-config.md). Never stored
in the repository.

| Field | Type | Rule |
|---|---|---|
| `account` | str | Exactly 12 digits |
| `region` | str | AWS region code, matches `^[a-z]{2}(-[a-z]+)+-\d$` |
| `domain_name` | str | The owner's zone name, lower case, no trailing dot, at least one dot, for example `example.com` |
| `subdomain` | str | Default `a11y`; one DNS label (`^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`) |
| `hosted_zone_id` | str | Route 53 zone ID, matches `^Z[A-Z0-9]{1,31}$` |
| `alert_email` | str | Contains exactly one `@` with text on both sides; never logged or printed |
| `service_online` | bool | Default `true`; accepts `true`/`false` (case-insensitive) only |
| `version` | str | Commit SHA (40 hex) or `local-<timestamp>` for manual deploys from a dirty tree |

Derived: `public_host = f"{subdomain}.{domain_name}"`; `public_url = f"https://{public_host}/mcp"`.

Validation errors name the field and the expected form, without echoing `alert_email`.

## ServiceLimits

Constants in `infra/a11y_infra/limits.py`, each citing its source. Changing one needs a new or amended ADR.

| Field | Online | Offline | Source |
|---|---|---|---|
| `rate_per_second` | 1 | 0 | ADR-0002, FR-003, FR-011 |
| `burst` | 10 | 0 | ADR-0002, FR-003, FR-011 |
| `reserved_concurrency` | 10 (equals `burst`) | 0 | ADR-0002 (amended), FR-004, FR-011 |
| `lambda_timeout_s` | 28 | 28 | FR-010 (below the 29 s integration timeout) |
| `integration_timeout_s` | 29 | 29 | FR-010; the most CDK accepts for HTTP API integrations |
| `memory_mb` | 1024 | 1024 | research R3 |
| `log_retention_days` | 30 | 30 | FR-013 |
| `budget_usd` | 5 | 5 | ADR-0002, FR-005 |
| `budget_early_actual_usd` | 1 | 1 | FR-005 (cost review) |
| `traffic_alarm_requests_per_hour` | > 1,000 | same | FR-014 (cost review) |
| `error_alarm_threshold` / period | ≥ 1 in 3600 s | same | FR-014 |
| `cert_expiry_alarm_days` | < 14 | same | FR-014 |

## Deployment

One version of the server at the public address. Recorded by GitHub (environment `production` deployments:
commit, time, trigger, status) and by Lambda (version number, description = commit SHA).

| Field | Where it lives |
|---|---|
| version (commit) | Lambda version description; GitHub deployment `sha` |
| time deployed | GitHub deployment `created_at`; CloudFormation stack event |
| trigger | GitHub run `event` (`push` = automatic after merge, `workflow_dispatch` = by hand); manual CLI deploys are logged by `deploy.py` |
| check result | `deploy.py` exit status and its log; GitHub deployment status |
| rollback target | The Lambda version `live` pointed to before this deployment, if any |

State transitions (driven by `scripts/deploy.py`, research R5):

```text
started ──cdk deploy fails──▶ failed (CloudFormation rolled back; previous version still live)
   │
   ▼
live (alias moved to new version)
   │
   ├─check passes──▶ succeeded
   │
   └─check fails──▶ rollback target exists? ──yes──▶ rolled_back (alias → target; CI failed)
                                           └─no───▶ failed (first deployment; service down; CI failed)
```

When `service_online` is false, the check is skipped and the state ends at `offline`.

## PublicAddress

| Field | Value |
|---|---|
| `host` | `DeployConfig.public_host` |
| `certificate` | ACM, DNS-validated in the owner's zone, auto-renewed |
| `dns_records` | `A` and `AAAA` alias for the host; one ACM validation `CNAME`. No other records in the zone are created or changed |
| `endpoint` | `https://<host>/mcp` only; the default `execute-api` endpoint is disabled |

## Alerts

All publish to SNS topic `a11y-audit-alerts`, which has one email subscription (`alert_email`).

| Alert | Trigger | Source |
|---|---|---|
| Budget | Monthly cost for tag `project=a11y-audit`: actual > $1, forecast > $5, actual > $5 (three notifications) | FR-005 |
| Server errors | `AWS/ApiGateway 5xx` + `A11yAudit Errors` (all tools) ≥ 1 in 1 hour; 429s excluded | FR-014 |
| Certificate expiry | `DaysToExpiry` < 14 | FR-014 |
| Traffic | `AWS/ApiGateway Count` (all requests, including 429s) > 1,000 in 1 hour | FR-014 |

## Tool-call metrics (change to feature 001)

The `tool_call` log line keeps its fields. Changes:

- `outcome` gains the value `invalid_input` for rejected queries (empty or over 200 characters). These record
  `Errors = 0`.
- The EMF block publishes each metric with dimension sets `[["tool"], []]`, adding an all-tools series.
