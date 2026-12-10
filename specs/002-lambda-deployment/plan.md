# Implementation Plan: Deploy the MCP Server to AWS

**Branch**: `002-lambda-deployment` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-lambda-deployment/spec.md`

**Constitution**: `.specify/memory/constitution.md` v1.1.0

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Run the existing server, unchanged in behavior, on AWS Lambda at `https://a11y.<owner's domain>/mcp`.

- **Container image:** the image bundles the AWS Lambda Web Adapter, so the normal HTTP entry point runs as-is
  ([ADR-0004](../../docs/adr/0004-lambda-web-adapter.md)).
- **Front door:** an API Gateway HTTP API enforces ADR-0002's limits: 1 request/s, burst 10, at most 10 copies
  running. It serves the custom domain with an ACM certificate validated in the owner's Route 53 zone.
- **Alerts:** one SNS topic carries the budget alerts ($1 actual, $5 forecast, $5 actual), the server-error
  alert, the certificate-expiry alert and a traffic alert (more than 1,000 requests in an hour) to the owner's
  email. There is no per-request access log, so a flood can't multiply log costs.
- **Deploys:** every merge to `main` deploys after CI passes, using GitHub OIDC and a project-only CDK bootstrap
  with a scoped execution policy ([ADR-0005](../../docs/adr/0005-deploy-from-github-with-oidc.md)).
- **Check and rollback:** `scripts/deploy.py` runs the deployment, calls `get_criterion("1.4.3")` at the public
  address, and moves the `live` alias back to the last good version if the check fails.

Small server-layer changes:
- The HTTP transport becomes stateless with JSON responses.
- An explicit allowed-hosts list with strict Host and Origin checking, which FastMCP 4.2.8 leaves off by default
  ([R2](research.md#r2-host-header-protection-behind-the-adapter)).
- Rejected queries no longer count as server errors in the metrics
  ([R8](research.md#r8-logs-metrics-alerts-and-budget-fr-005-fr-013-fr-014-clarification-q3)).

CI gains the container test and the final `cdk synth` step, which closes feature 001's WF exception.

## Technical Context

**Language/Version**: Python 3.12+, managed with `uv` (dependencies pinned in `uv.lock`)

**Primary Dependencies**:
- **Runtime:** FastMCP `>=4.2,<5.0`. No new runtime dependencies.
- **New `infra` dependency group:** `aws-cdk-lib` 2.x, `constructs` 10.x and `boto3`, used for `deploy.py` and
  rollback. They are never installed in the image.
- **CDK CLI:** pinned in `infra/package-lock.json`.
- **Container:** `python:3.12-slim-bookworm` and the AWS Lambda Web Adapter, both pinned by digest
  ([R10](research.md#r10-container-image)).

**MCP Transport**: Streamable HTTP (hosted, stateless with JSON responses) and stdio (local)

**Standards Data**: Bundled WCAG 2.2 JSON and manifest, unchanged. They ship inside the image and the hash is
checked at Lambda startup.

**Storage**: N/A. No database. AWS holds logs (30 days) and metrics (CloudWatch's fixed retention).

**Testing**: `pytest`:
- Unit tests for config, deploy script and check scripts.
- Server-layer tests for the HTTP mode, allowed hosts and metrics.
- CDK assertion tests (`tests/infra/`).
- A container integration test (`-m container`).
- The existing contract tests, unchanged.

No eval set (no model output).

**Quality Gates**: `ruff` (lint, format), `pyright` (strict for `src/`, `infra/`, `scripts/`), `pytest` (including
the container test), then `cdk synth`

**Target Platform**: AWS Lambda (arm64, container image) behind an API Gateway HTTP API, in one region chosen at
deployment; ADR-0001, ADR-0004

**Project Type**: MCP server (web service + library) plus infrastructure as code

**WCAG Target**: N/A (no change to WCAG handling)

**Model Output**: No

**Performance Goals**: Cold first answer ≤ 10 s, warm ≤ 1 s (SC-002); live within 15 minutes of a merge (SC-008)

**Constraints**:
- **Limits (ADR-0002, amended):** 1 request/s, burst 10, concurrency 10.
- **Timeouts:** 29 s per request at API Gateway (function 28 s), within FR-010's 30 s.
- **Cost:** $5 budget with a $1 early warning; about $0.05–0.40 a month expected. Whether rejected requests are
  billed is measured during testing (SC-010).
- **Repository contents:** no account ID, domain, zone ID or email in the repo.
- **Credentials:** no long-lived AWS keys.

**Scale/Scope**: 1–2 sessions a day, one environment, one region

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked before research and again after design. **Result: pass, no exceptions.** Wildcard permissions are
covered by ADR-0005, as Principle VI requires.

| # | Principle | How this plan complies | Status |
|---|-----------|------------------------|--------|
| I | Accessible by Default | Tool responses are unchanged. The HTTP-level error bodies state what happened in words ([contract](contracts/public-endpoint.md#http-level-answers)). `docs/deploy.md` and the README section are checked against WCAG 2.2 AA, including a VoiceOver read (quickstart scenario 16) | Pass |
| II | Source Fidelity and Attribution | The same bundled data and manifest ship in the image, and the hash is checked at Lambda startup. Nothing is fetched at request time. A version that fails the hash check never keeps serving ([R5](research.md#r5-versions-alias-and-automatic-rollback-clarification-q2)) | Pass |
| III | Honest Results | N/A: no findings or audit output in this feature. Obsolete handling is unchanged | N/A |
| IV | Spec-Driven, Small Features | Specify and clarify are done (3 questions), and analyze runs before implement. The feature ships and demos on its own (quickstart demo). New decisions are recorded as ADR-0004 (runtime adapter) and ADR-0005 (deploy permissions) | Pass |
| V | Tested and Measured | Existing contract tests are unchanged and still run. New tests are written before the code: CDK assertions for every limit, alarm and permission (I-01–I-21), deploy-script state tests with fakes (P-01–P-08), a container test with the public Host header (K-01–K-06), and server-layer HTTP tests (A-01–A-05). The post-deployment check validates the live server (FR-012). No model output | Pass |
| VI | Secure and Least Privilege | The tool stays read-only. GitHub OIDC with a trust policy limited to the `production` environment, and no stored keys. Project-only bootstrap with a scoped execution policy. Wildcards are listed in ADR-0005 and enforced by test I-15. The function role has logging permissions only. Secrets and the email are GitHub environment secrets, masked in public logs. Strict Host and Origin checking stays on. No per-request access log, so no caller IP or user agent is stored | Pass |
| VII | Cost-Aware and Observable | $5 budget filtered by project tag, with $1 and forecast warnings, and a traffic alarm for floods. Scales to zero (Lambda). JSON logs with request ID and tool; no access log, so a flood can't multiply log costs. Latency and error metrics per tool plus an all-tools series. Error and certificate alerts (FR-014). Cost estimate about $0.40 a month ([R8](research.md#r8-logs-metrics-alerts-and-budget-fr-005-fr-013-fr-014-clarification-q3)) | Pass |
| VIII | Simplicity and Portability | No database, queue or new runtime service. No Lambda code in `src/`; the adapter is outside the package. `domain/` is untouched. CDK, boto3 and the CLI live in a separate `infra` group and lockfiles | Pass |
| TC | Technology Constraints | Python 3.12+/uv, FastMCP 4.x, bundled data, AWS CDK (Python) for all infrastructure, hosting per ADR-0001. axe-core is N/A here | Pass |
| WF | Development Workflow | The branch matches the spec directory. CI runs lint → type check → tests (unit, contract, infra, container) → evals (N/A) → `cdk synth`, then deploy on `main` only. This closes feature 001's WF exception. Done = acceptance scenarios pass + the docs meet Principle I + the quickstart demo works on the live address | Pass |

**ADRs required by this plan**:
- [ADR-0004](../../docs/adr/0004-lambda-web-adapter.md) Run FastMCP on Lambda with the AWS Lambda Web Adapter (new).
- [ADR-0005](../../docs/adr/0005-deploy-from-github-with-oidc.md) Deploy from GitHub with OIDC and a project-only,
  scoped CDK bootstrap (new; lists the permitted wildcards).

ADR-0001's example memory and timeout (2–3 GB, about 60 s) are not used for this tool. The spec's assumption
records that the audit feature revisits them, so no amendment is needed.

## Project Structure

### Documentation (this feature)

```text
specs/002-lambda-deployment/
├── plan.md                       # This file
├── research.md                   # Phase 0: decisions R1–R14
├── data-model.md                 # Phase 1: DeployConfig, ServiceLimits, Deployment states, alerts
├── quickstart.md                 # Phase 1: local checks, setup, 16 validation scenarios, demo
├── contracts/
│   ├── public-endpoint.md        # HTTP behavior of the public address (MCP tools: see feature 001)
│   └── deployment-config.md      # Inputs, commands, exit codes, automatic deploy rules
├── checklists/requirements.md
└── tasks.md                      # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
Dockerfile                        # multi-stage; slim Python + Web Adapter extension (R10)
.dockerignore
pyproject.toml                    # + `infra` dependency group; pyright/ruff cover infra/ and scripts/; pytest marker `container`
.gitignore                        # + infra/cdk.out/, infra/node_modules/, cdk.context.json
.github/workflows/ci.yml          # check job on ubuntu-24.04-arm: … → container test → cdk synth; deploy job (main only)
README.md                         # + "Use the hosted server" section (address, limits, 429 note for demos)

src/a11y_audit/server/            # small changes only; domain/ untouched
├── app.py                        # http: stateless_http + json_response; allowed hosts from A11Y_ALLOWED_HOSTS
├── criterion_tool.py             # raise InvalidQueryError (ToolError subclass) for InputError
└── observability.py              # invalid_input outcome with Errors 0; EMF dimensions [["tool"], []]

infra/
├── app.py                        # CDK app: DeployAccessStack + ServiceStack, project synthesizer qualifier
├── cdk.json
├── package.json                  # pins the aws-cdk CLI
├── package-lock.json
└── a11y_infra/
    ├── __init__.py
    ├── config.py                 # DeployConfig: context/env → validated values (data-model)
    ├── limits.py                 # ServiceLimits constants with sources
    ├── access_stack.py           # OIDC provider, GitHub role, A11yAuditCfnExecution policy (ADR-0005)
    └── service_stack.py          # function, version + alias, HTTP API, domain, cert, records, logs, alarms, SNS, budget

scripts/
├── deploy.py                     # setup / deploy / check / rollback / offline / destroy (R5, R11, R12)
├── remote_check.py               # post-deployment check and --full comparison (R9)
└── burst_check.py                # manual limits check (SC-003)

docs/
├── deploy.md                     # owner runbook: setup, deploy, offline, rollback, removal, troubleshooting
└── adr/
    ├── 0004-lambda-web-adapter.md
    └── 0005-deploy-from-github-with-oidc.md

tests/
├── unit/
│   ├── test_app_http.py          # A-01–A-05
│   ├── test_observability.py     # + O-08, O-09; O-03 updated
│   ├── test_deploy_config.py     # G-01–G-08
│   ├── test_deploy_script.py     # P-01–P-08
│   └── test_check_scripts.py     # Q-01–Q-04, B-01–B-03
├── infra/
│   ├── conftest.py               # synth both stacks once with placeholder config
│   ├── test_service_stack.py     # I-01–I-13, I-17, I-19, I-21
│   └── test_access_stack.py      # I-14–I-16, I-18, I-20
└── integration/
    └── test_container.py         # K-01–K-06 (marker `container`)
```

**Structure Decision**: Keep the single `a11y_audit` package with its `domain/` and `server/` split. Infrastructure
lives in `infra/` as its own small Python package, `a11y_infra`, with its own dependency group. Operational
scripts live in `scripts/`. None of it ships in the server image.

## Test Plan

Every case is written before or with the code it covers (Principle V). IDs are referenced from `tasks.md`.
Feature 001's tests keep running unchanged, except O-03, which is updated as described below. Infra tests synthesize with
placeholder config (`example.com`, zone `Z0000000000000`, account `111111111111`, region `us-east-1`,
`alerts@example.com`, commit `0` × 40) and need no AWS access.

### `tests/unit/test_app_http.py`: HTTP mode and allowed hosts

Each test starts the HTTP app with uvicorn on a free local port in a background thread.

| ID | Case | Expected | Checks |
|---|---|---|---|
| A-01 | Stateless JSON mode | `initialize` then `tools/call get_criterion "1.4.3"` work as two independent POSTs without a session ID. The responses are `application/json` | R1, FR-001 |
| A-02 | No standalone stream | `GET /mcp` → 405 | contract |
| A-03 | Allowed hosts set | With `A11Y_ALLOWED_HOSTS=a11y.example.test`: a request with that `Host` → 200; `Host: evil.example` → 421 | R2, Principle VI |
| A-04 | Allowed hosts unset | Local behavior unchanged: a request with `Host: 127.0.0.1:<port>` → 200 | R2 |
| A-05 | Oversized request | A 1 MB `tools/call` (a `query` of 1,000,000 characters) gets the feature 001 "too long" error, not a crash, and the next normal request succeeds | Edge cases |

### `tests/unit/test_observability.py`: additions

| ID | Case | Expected | Checks |
|---|---|---|---|
| O-03 (updated) | Server error | A forced internal exception gives `Errors` 1 and `error` naming the type. Success gives `Errors` 0 | CR-009 |
| O-08 | Invalid input | `""` and a 201-character query log `outcome = "invalid_input"` and `Errors` 0, still with no query text. The tool still returns the feature 001 `isError` message (C-10 unchanged) | FR-014, R8 |
| O-09 | All-tools series | The EMF `Dimensions` is `[["tool"], []]` | R8 |

### `tests/unit/test_deploy_config.py`: DeployConfig

| ID | Case | Expected | Checks |
|---|---|---|---|
| G-01 | Valid input | Fields parsed. `public_host = "a11y.example.com"`, `public_url = "https://a11y.example.com/mcp"` | data-model |
| G-02 | Each required field missing | An error names the field and the expected form | contract |
| G-03 | Each field malformed (account 11 digits, region `US-East`, domain with trailing dot, zone without `Z`, subdomain `a.b`, email without `@`) | An error names the field | data-model |
| G-04 | Email never echoed | No error message or `repr` contains the email value | CR-007 |
| G-05 | `service_online` | `true`/`FALSE` parsed. `yes` rejected. Default `true` | FR-011 |
| G-06 | Subdomain default | `a11y` when not given | FR-009 |
| G-07 | Context over environment | When both are set, CDK context wins | contract |
| G-08 | Version | A 40-hex SHA is accepted. Anything else is rejected unless it matches `local-<timestamp>` | data-model |

### `tests/infra/test_service_stack.py`: service stack (CDK assertions)

| ID | Case | Expected | Checks |
|---|---|---|---|
| I-01 | Function | One Lambda function: image package type, `arm64`, 1024 MB, timeout 28, reserved concurrency 10 (equal to the burst limit I-04 checks), env `A11Y_ALLOWED_HOSTS = a11y.example.com`. No environment variable holds the email or account | FR-004, FR-010, R2, R3 |
| I-02 | Version and alias | One `AWS::Lambda::Version` whose description is the commit, and one alias `live` pointing at it | R5 |
| I-03 | API route | One HTTP API with exactly one route, `ANY /mcp`, integrated with the alias ARN (not `$LATEST`), timeout 29000 ms | FR-001, FR-010 |
| I-04 | Throttling | Stage `$default` with `ThrottlingRateLimit` 1 and `ThrottlingBurstLimit` 10 | FR-003, ADR-0002 |
| I-05 | Single address | `DisableExecuteApiEndpoint` true | FR-009 |
| I-06 | Custom domain | Domain name `a11y.example.com`, regional, TLS 1.2. Certificate for that name with DNS validation in zone `Z0000000000000`. API mapping to `$default` | FR-009 |
| I-07 | Only our DNS records | The only `AWS::Route53::RecordSet` resources are `A` and `AAAA` for `a11y.example.com.` in the given zone. No `AWS::Route53::HostedZone` is created | FR-009, spec Assumptions |
| I-08 | Logs | The function log group has retention 30 and DeletionPolicy Delete. The stage has no access log settings, and there is no API Gateway log group | FR-013, CR-008 |
| I-09 | Budget | One monthly COST budget of 5 USD, filtered by `user:project$a11y-audit`, with exactly three notifications to the SNS topic: ACTUAL > 20%, FORECASTED > 100%, ACTUAL > 100% | FR-005, SC-004 |
| I-10 | Alert topic | One SNS topic with one email subscription (`alerts@example.com`). The topic policy allows `budgets.amazonaws.com` and `cloudwatch.amazonaws.com` to publish. No KMS key | FR-005, FR-014, R8 |
| I-11 | Server-error alarm | Metric math summing `AWS/ApiGateway 5xx` (this API and stage) and `A11yAudit Errors` (no dimensions); period 3600; threshold ≥ 1; `TreatMissingData` notBreaching; action is the SNS topic. No 4xx or 429 metric in the expression | FR-014, SC-009 |
| I-21 | Traffic alarm | `AWS/ApiGateway Count` for this API and stage, statistic Sum, period 3600, `GreaterThanThreshold` 1000, `TreatMissingData` notBreaching, action the SNS topic | FR-014 |
| I-12 | Certificate alarm | `AWS/CertificateManager DaysToExpiry` for this certificate, `LessThanThreshold` 14, period 86400, action the SNS topic | FR-014 |
| I-13 | Offline | With `service_online=false`: throttling 0/0 and reserved concurrency 0. Everything else is identical to online | FR-011, R11 |
| I-17 | Tags | Every taggable resource in both stacks has the tag `project = a11y-audit` | R8, SC-006 |
| I-19 | Function role | The function's role has only CloudWatch Logs permissions for its own log group, plus what's needed to pull its ECR image | Principle VI |

### `tests/infra/test_access_stack.py`: deploy access stack and synthesis

| ID | Case | Expected | Checks |
|---|---|---|---|
| I-14 | GitHub trust | The role trusts the GitHub OIDC provider with `StringEquals` `aud = sts.amazonaws.com` and `sub = repo:mituller@203721/accessibility-checker@1490325794:environment:production`. No `StringLike` or wildcard in `sub` | FR-008, edge case (forks) |
| I-15 | Wildcard guard | Across both stacks, every IAM statement whose action or resource contains `*` matches an entry in the ADR-0005 allowlist (kept as data in the test) | Principle VI, ADR-0005 |
| I-16 | GitHub role permissions | Only `sts:AssumeRole` on the four `cdk-a11yaudit-*` roles; `lambda:GetAlias` and `lambda:UpdateAlias` on the `a11y-audit` function (alias calls are authorized on it); `cloudformation:DescribeStacks` on the two stacks. Max session 1 hour | FR-008, R6 |
| I-18 | No lookups, inputs only where needed | Synthesis makes no context lookups and writes no `cdk.context.json`. In the synthesized templates, each placeholder value appears only in these properties: `example.com` and `a11y.example.com` in the hosted zone name, certificate, custom domain, record names and the `A11Y_ALLOWED_HOSTS` variable; `Z0000000000000` in the hosted zone ID references; `alerts@example.com` only in the SNS subscription endpoint; `111111111111` only inside ARNs and the stack environment. Any other occurrence fails | spec Assumptions, CR-007 |
| I-20 | Project bootstrap | Both stacks use a synthesizer with qualifier `a11yaudit` | R7 |

### `tests/unit/test_deploy_script.py`: `scripts/deploy.py` (fakes for the CDK runner, Lambda client and check)

| ID | Case | Expected | Checks |
|---|---|---|---|
| P-01 | Invalid config | Exit 4. No CDK, Lambda or check call | contract |
| P-02 | Success | Reads the alias, deploys with the commit and config as context, check passes → exit 0, alias not touched | FR-008, FR-012 |
| P-03 | Check fails, previous exists | `update_alias(live → previous)`, check re-run, exit 1 | FR-012, US3 #3 |
| P-04 | Check fails, first deployment | No `update_alias`, exit 2 | spec edge case |
| P-05 | CDK fails | Exit 3. No alias change, no check | US3 #3, edge case (interrupted) |
| P-06 | Offline | Deploys with `service_online=false`, skips the check, exit 0 | FR-011 |
| P-07 | Rollback check also fails | Still exit 1, with a message saying the previous version also failed the check | FR-012 |
| P-08 | Email never printed | Across P-01–P-07, captured stdout and stderr never contain the email | CR-007 |

### `tests/unit/test_check_scripts.py`: `remote_check.py` and `burst_check.py`

| ID | Case | Expected | Checks |
|---|---|---|---|
| Q-01 | Live local server | `remote_check` against the app from A-01 → exit 0, prints "found 1.4.3" | FR-012 |
| Q-02 | Unreachable | Closed port, retries 2 with a 0 s delay → exit 1, message says the server could not be reached | FR-012 |
| Q-03 | Wrong answer | A stub server that answers `not_found` → exit 1, message names the outcome | FR-012 |
| Q-04 | `--full` | Against the local server: 10 of 10 identical to in-process, exit 0 | SC-001 |
| B-01 | Burst summary | With a fake transport returning 10 × 200 and 20 × 429, then 200: prints the counts in words, exit 0 when ≤ 13 succeeded and the later request succeeded | SC-003 |
| B-02 | Limit not enforced | A fake with 30 × 200 → exit 1, message says the limit was not enforced | SC-003 |
| B-03 | Server errors in a burst | A fake with 10 × 200, 18 × 429 and 2 × 500, then 200 → exit 1, message names the 2 server errors | SC-003, FR-004 |

### `tests/integration/test_container.py`: image (marker `container`; needs Docker)

| ID | Case | Expected | Checks |
|---|---|---|---|
| K-01 | Builds | `docker build` succeeds for `linux/arm64` | R10 |
| K-02 | Serves under Lambda conditions | Run with `--read-only --tmpfs /tmp` and `A11Y_ALLOWED_HOSTS=a11y.example.test`; an MCP call with `Host: a11y.example.test` → found 1.4.3 | R2, R10, FR-001 |
| K-03 | Rejects other hosts | `Host: other.example` → 421 | R2 |
| K-04 | Contents | The image has `/opt/extensions/lambda-adapter`, and has no `.git`, `tests`, `specs`, `.venv` from the host, or `.env*` | R10, Principle VI |
| K-05 | Non-root | The process user is not root | Principle VI |
| K-06 | Startup log | The container's first log line is the JSON `startup` event with the data hash | CR-003, Principle VII |

### Not automated (quickstart)

These need the live AWS account and are run during the feature's testing: quickstart scenarios 1–16, covering
cold start, the real 429 burst, budget, the error-alert email, the billing measurement for rejected requests (SC-010), automatic deploy within 15 minutes 10 times
(SC-008), rollback, offline, removal and the docs accessibility check. `scripts/remote_check.py` and
`burst_check.py` automate the measurable parts.

## Complexity Tracking

No exceptions. Feature 001's WF exception (no `cdk synth`) ends with this feature.
