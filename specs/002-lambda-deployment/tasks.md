---

description: "Task list for feature 002: Deploy the MCP Server to AWS"
---

# Tasks: Deploy the MCP Server to AWS

**Input**: Design documents from `/specs/002-lambda-deployment/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/public-endpoint.md, contracts/deployment-config.md, quickstart.md

**Tests**: REQUIRED (constitution Principle V). This feature adds no MCP tool and no model output. Feature 001's
contract tests keep running unchanged. New test IDs (A, O, G, I, P, Q, B, K) are defined in the
[plan's Test Plan](plan.md#test-plan); each test task names the IDs it covers.

**Organization**: Tasks are grouped by user story so each story can be built and checked on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story from spec.md (US1, US2, US3)
- **Owner**: Tasks marked *(owner)* need the owner's AWS account, GitHub settings or a screen reader, so they
  can't be completed by code changes alone

## Path Conventions

- Server layer: `src/a11y_audit/server/` (`domain/` is not changed by this feature)
- Infrastructure: `infra/` (package `a11y_infra`), CDK CLI pinned in `infra/package.json`
- Operational scripts: `scripts/`
- Tests: `tests/unit/`, `tests/infra/`, `tests/integration/`
- ADRs: `docs/adr/` (ADR-0004 and ADR-0005 written during planning)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Tooling and layout for infrastructure code, scripts and the container

- [X] T001 Add the `infra` dependency group (`aws-cdk-lib` 2.x, `constructs` 10.x, `boto3`) to pyproject.toml, then run `uv lock` and commit uv.lock (research R13)
- [X] T002 Update tool config in pyproject.toml: pyright `include` adds `infra` and `scripts` (strict); ruff covers both; pytest registers the marker `container` and skips it unless `-m container` is given; `pythonpath` adds `infra` (research R13)
- [X] T003 [P] Add `infra/cdk.out/`, `infra/node_modules/` and `cdk.context.json` to .gitignore, keeping existing lines (research R4)
- [X] T004 [P] Create infra/package.json pinning the latest stable `aws-cdk` CLI 2.x, then run `npm install --prefix infra` and commit infra/package-lock.json (research R13)
- [X] T005 [P] Create infra/cdk.json with `"app": "uv run --group infra python app.py"` and no feature flags that need lookups; create the empty package infra/a11y_infra/__init__.py
- [X] T006 [P] Create .dockerignore excluding `.git`, `.venv`, `node_modules`, `infra/`, `specs/`, `tests/`, `docs/`, `.env*`, `__pycache__` (research R10)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Validated deployment inputs, fixed limits and the CDK app skeleton, which every story builds on

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T007 [P] Write tests G-01 to G-08 for DeployConfig in tests/unit/test_deploy_config.py (plan Test Plan; contracts/deployment-config.md)
- [X] T008 Implement `DeployConfig` in infra/a11y_infra/config.py: build it from CDK context or `A11Y_*` environment variables, with context taking precedence. Validate each field per data-model.md `DeployConfig.account`, `DeployConfig.region`, `DeployConfig.domain_name`, `DeployConfig.subdomain`, `DeployConfig.hosted_zone_id`, `DeployConfig.alert_email`, `DeployConfig.service_online` and `DeployConfig.version`. Derive `public_host` and `public_url`. Errors name the field and never include the email; `__repr__` masks it (makes T007 pass)
- [X] T009 [P] Create infra/a11y_infra/limits.py with the online and offline values of data-model.md `ServiceLimits.rate_per_second`, `ServiceLimits.burst`, `ServiceLimits.reserved_concurrency`, `ServiceLimits.lambda_timeout_s`, `ServiceLimits.integration_timeout_s`, `ServiceLimits.memory_mb`, `ServiceLimits.log_retention_days`, `ServiceLimits.budget_usd`, `ServiceLimits.budget_early_actual_usd`, `ServiceLimits.error_alarm_threshold`, `ServiceLimits.traffic_alarm_requests_per_hour` and `ServiceLimits.cert_expiry_alarm_days`, each with a comment citing its source
- [X] T010 [P] Write test I-20 (both stacks use qualifier `a11yaudit`) and the shared fixture tests/infra/conftest.py, which synthesizes the app once with the plan's placeholder config (online and offline), in tests/infra/test_access_stack.py
- [X] T011 Create infra/app.py: read `DeployConfig`, then create `A11yAuditService` (and, from US3, `A11yAuditDeployAccess`) with `DefaultStackSynthesizer(qualifier="a11yaudit")`, `env` from config, and the tag `project=a11y-audit` applied app-wide. Expose a `build_app(config) -> App` function for tests (research R7, R13; makes I-20 pass)
- [X] T012 Create the empty `ServiceStack` class in infra/a11y_infra/service_stack.py, taking `DeployConfig` and `ServiceLimits`, and verify that `npx --prefix infra cdk synth` with the placeholder context from quickstart §1 succeeds without AWS credentials

**Checkpoint**: Config validates, the CDK app synthesizes, and story work can start

---

## Phase 3: User Story 1 - Use the hosted server from any MCP client (Priority: P1) 🎯 MVP

**Goal**: The server runs on Lambda behind API Gateway at `https://a11y.<domain>/mcp`, giving the same answers as a local run

**Independent Test**: From a computer that has never run the project, `scripts/remote_check.py --url https://a11y.<domain>/mcp --full` reports 10 of 10 identical (SC-001), and an MCP client lists exactly `get_criterion`

> Don't share the address publicly until US2 (limits and budget) is deployed (spec US2 priority note).

### Tests for User Story 1 (REQUIRED) ⚠️

> **Write these tests first and check that they fail before implementing**

- [X] T013 [P] [US1] Write tests A-01 to A-05 (stateless JSON mode, `GET /mcp` 405, allowed hosts set and unset, 1 MB request answered with an error and the next request still succeeds), starting the HTTP app with uvicorn on a free port in a background thread, in tests/unit/test_app_http.py
- [X] T014 [P] [US1] Write tests K-01 to K-06 (build arm64, read-only run with public Host header, 421 for other hosts, image contents, non-root, startup log line) using the `docker` CLI via `subprocess`, marked `container`, in tests/integration/test_container.py
- [X] T015 [P] [US1] Write service-stack tests I-01 (function settings except concurrency, which is US2), I-02, I-03, I-05, I-06, I-07 and I-19 in tests/infra/test_service_stack.py
- [X] T016 [P] [US1] Write tests Q-01 to Q-04 for remote_check.py (local live server, unreachable server with fast retries, stub server answering not_found, `--full` comparison) in tests/unit/test_check_scripts.py
- [X] T017 [P] [US1] Write deploy-script tests P-01, P-02 and P-05, with fakes injected for the CDK runner, Lambda client and check function, in tests/unit/test_deploy_script.py

### Implementation for User Story 1

- [X] T018 [US1] In src/a11y_audit/server/app.py, run the HTTP transport with `stateless_http=True` and `json_response=True`. Read `A11Y_ALLOWED_HOSTS` (comma-separated) and, when set, pass it to FastMCP as the allowed hosts so the check runs in strict mode. Leave local behavior unchanged when it isn't set. Pass the options through the API FastMCP 4.2.8 actually exposes (`http_app` / `run` arguments or `fastmcp.settings`), as confirmed by T013 (research R1, R2; makes A-01 to A-05 pass)
- [X] T019 [US1] Write the multi-stage Dockerfile:
  - `python:3.12-slim-bookworm` pinned by digest; `uv` copied from `ghcr.io/astral-sh/uv` (pinned).
  - `uv sync --locked --no-dev --no-editable`.
  - Web Adapter copied from `public.ecr.aws/awsguru/aws-lambda-adapter` (latest release, pinned by digest) to `/opt/extensions/lambda-adapter`.
  - `ENV PORT=8080 AWS_LWA_READINESS_CHECK_PROTOCOL=tcp HOME=/tmp`.
  - A non-root user.
  - `CMD ["a11y-audit","--transport","http","--host","0.0.0.0","--port","8080"]`.

  Research R10, ADR-0004; makes K-01 to K-06 pass.
- [X] T020 [US1] Implement the core of `ServiceStack` in infra/a11y_infra/service_stack.py:
  - **Function:** `DockerImageFunction` from the repo root (platform `linux/arm64`) with memory, timeout and env `A11Y_ALLOWED_HOSTS` from data-model.md `PublicAddress.host`, using the ServiceLimits fields cited in T009.
  - **Version and alias:** a published version with `DeployConfig.version` as its description, and alias `live`.
  - **Function log group:** `/aws/lambda/a11y-audit`.
  - **API:** HTTP API with one route `ANY /mcp` integrated with the alias (timeout `ServiceLimits.integration_timeout_s`), and `disable_execute_api_endpoint=True`.
  - **Endpoint:** per data-model.md `PublicAddress.endpoint`.
  - **Certificate:** per data-model.md `PublicAddress.certificate`, validated in the zone from `HostedZone.from_hosted_zone_attributes` (never `from_lookup`).
  - **Domain:** a regional custom domain with TLS 1.2 and an API mapping.
  - **DNS records:** per data-model.md `PublicAddress.dns_records`, for `PublicAddress.host`.
  - **Output:** `PublicUrl` as a stack output.

  Research R3, R4, R5; makes I-01, I-02, I-03, I-05, I-06, I-07 and I-19 pass.
- [X] T021 [P] [US1] Implement scripts/remote_check.py:
  - `--url`, plus `--retries` (default 4) and `--delay` (default 5 s), with a 15 s timeout per attempt.
  - Uses FastMCP `Client(StreamableHttpTransport(url))` to call `get_criterion("1.4.3")` and requires outcome `found` and number `1.4.3`.
  - `--full` runs feature 001 quickstart scenarios 1–10 against both remote and in-process (`create_app()`), comparing outcome, structured content and text.
  - Messages are in words. Exit 0 or 1.

  Research R9; makes Q-01 to Q-04 pass.
- [X] T022 [US1] Implement the deploy path of scripts/deploy.py (fake-injectable, `main(argv) -> int`):
  1. Validate `DeployConfig` (exit 4).
  2. Read the alias `live` (none on first deploy).
  3. Run `npx --prefix infra cdk deploy A11yAuditService --require-approval never` with config as context and `DeployConfig.version` from `git rev-parse HEAD`, or `local-<timestamp>` if the tree is dirty (exit 3 on failure).
  4. Run `remote_check` against `DeployConfig.public_url`.

  Follow the state transitions in data-model.md `Deployment`. In this task a failed check simply exits non-zero; rollback is T041. Never print `DeployConfig.alert_email`. Makes P-01, P-02 and P-05 pass.
- [X] T023 [US1] Run the container test locally (`uv run pytest -m container`) and the full unit and infra suite (`uv run pytest`); fix failures
- [ ] T024 [US1] *(owner)* First manual deployment, following quickstart §2 steps 1 and 5:
  - Check the Lambda concurrency quota.
  - Run `cdk bootstrap` with qualifier `a11yaudit` and toolkit stack `A11yAuditToolkit` (default execution policy for now; it is replaced in T044).
  - Run `uv run --group infra scripts/deploy.py`.
- [X] T025 [US1] *(owner)* Validate quickstart scenarios 1 to 4 and 6 against the live address (SC-001, SC-002, US1 #1–4), and record the results in specs/002-lambda-deployment/quickstart.md under a "Results" heading

**Checkpoint**: The hosted server answers like the local one. Limits are not active yet, so keep the address private.

---

## Phase 4: User Story 2 - Owner is protected from runaway cost and abuse (Priority: P2)

**Goal**: ADR-0002's limits, a $5 budget alert, and a way to take the service offline without deleting it

**Independent Test**: `scripts/burst_check.py` shows at most 13 of 30 requests succeeded and the rest got 429, and a request 60 s later succeeds. The budget exists at $5 with your email. `SERVICE_ONLINE=false` makes every request get 429 within 5 minutes.

### Tests for User Story 2 (REQUIRED) ⚠️

- [X] T026 [P] [US2] Add service-stack tests I-01 (reserved concurrency 10), I-04, I-09 (three notifications), I-10, I-13, I-17 and I-21 (traffic alarm) to tests/infra/test_service_stack.py
- [X] T027 [P] [US2] Add tests B-01 to B-03 for burst_check.py, using a fake transport, to tests/unit/test_check_scripts.py
- [X] T028 [P] [US2] Add deploy-script test P-06 (offline: deploys with `service_online=false`, skips the check, exit 0) to tests/unit/test_deploy_script.py

### Implementation for User Story 2

- [X] T029 [US2] In infra/a11y_infra/service_stack.py:
  - Set stage `$default` throttling and the function's reserved concurrency from `ServiceLimits.rate_per_second`, `ServiceLimits.burst` and `ServiceLimits.reserved_concurrency`, choosing online or offline values by `DeployConfig.service_online` (data-model.md).
  - Add SNS topic `a11y-audit-alerts`, with no KMS key, an email subscription to `DeployConfig.alert_email`, and a topic policy allowing `budgets.amazonaws.com` and `cloudwatch.amazonaws.com` to publish.
  - Add a monthly COST budget of `ServiceLimits.budget_usd`, filtered by `user:project$a11y-audit`, with three notifications to the topic: actual above `ServiceLimits.budget_early_actual_usd`, forecast above `ServiceLimits.budget_usd`, and actual above `ServiceLimits.budget_usd` (data-model.md `Alerts`).
  - Add the traffic alarm: `AWS/ApiGateway Count` for this API and stage, Sum over 3600 s, above `ServiceLimits.traffic_alarm_requests_per_hour`, missing data not breaching, action the topic.

  Research R3, R8, R11; makes I-01, I-04, I-09, I-10, I-13, I-17 and I-21 pass.
- [X] T030 [P] [US2] Implement scripts/burst_check.py:
  - `--url`, `--count` (default 30), `--seconds` (default 2; spreads requests evenly when larger, for quickstart scenario 17); sends concurrent `initialize` POSTs with `httpx`, which FastMCP already depends on.
  - Reports, in words, how many succeeded, how many got 429 and how many got any other status (such as 5xx); then waits 60 s and sends one more request.
  - Exit 0 if ≤ 13 succeeded, none got a status other than 200 or 429, and the later request succeeded; else 1.

  Research R9; makes B-01 to B-03 pass.
- [X] T031 [US2] Add `--offline` and `--online` to scripts/deploy.py. They override `DeployConfig.service_online` for this run and skip the post-deployment check when offline (data-model.md `Deployment`, offline state). Makes P-06 pass.
- [ ] T032 [US2] *(owner)* Deploy with `scripts/deploy.py`, then:
  - confirm the SNS subscription email;
  - run quickstart scenarios 5, 7, 8, 14 and 17 (burst, concurrency, budget, offline and back, traffic alert);
  - the next day, run scenario 18: read the billed API request count in Cost Explorer and record whether rejected requests are billed in docs/deploy.md (SC-010);
  - activate the cost allocation tag with `aws ce update-cost-allocation-tags-status` once it is available;
  - record the results.

**Checkpoint**: Limits and budget are active, so the address can be shared.

---

## Phase 5: User Story 3 - Owner deploys, updates and observes the server repeatably (Priority: P3)

**Goal**:
- Automatic deployment from `main` through GitHub OIDC, with the post-deployment check and automatic rollback.
- CI validates the infrastructure.
- 30-day logs, metrics, and error and certificate alerts.
- Documented removal.

**Independent Test**: Merge a visible change, and it's live at the same address within 15 minutes with no manual step. A deliberately broken merge fails the deploy job and the previous version keeps serving. The call appears in the logs and metrics, and the error alert email arrives.

### Tests for User Story 3 (REQUIRED) ⚠️

- [X] T033 [P] [US3] Update test O-03 and add O-08 (invalid input: outcome `invalid_input`, `Errors` 0, no query text, tool message unchanged) and O-09 (EMF dimensions `[["tool"], []]`) in tests/unit/test_observability.py
- [X] T034 [P] [US3] Add service-stack tests I-08, I-11 and I-12 to tests/infra/test_service_stack.py
- [X] T035 [P] [US3] Add access-stack tests I-14, I-15 (with the ADR-0005 wildcard allowlist kept as data in the test), I-16 and I-18 to tests/infra/test_access_stack.py
- [X] T036 [P] [US3] Add deploy-script tests P-03, P-04, P-07 and P-08 to tests/unit/test_deploy_script.py

### Implementation for User Story 3

- [X] T037 [P] [US3] In src/a11y_audit/server/criterion_tool.py, add `InvalidQueryError(ToolError)` and raise it for domain `InputError`, with the same message as before. Confirm that feature 001's contract tests C-09 to C-11 still pass unchanged (research R8)
- [X] T038 [US3] In src/a11y_audit/server/observability.py, log `outcome="invalid_input"` with `Errors=0` for `InvalidQueryError`, keep `Errors=1` for other exceptions, and set the EMF `Dimensions` to `[["tool"], []]` (data-model.md "Tool-call metrics"; makes O-03, O-08 and O-09 pass)
- [X] T039 [US3] In infra/a11y_infra/service_stack.py:
  - Set the function log group to retention `ServiceLimits.log_retention_days` and removal policy DESTROY. Configure no API Gateway access log (research R8, cost review).
  - Add the server-error alarm: metric math summing API 5xx and `A11yAudit Errors` (no dimensions) over 3600 s, threshold `ServiceLimits.error_alarm_threshold`, missing data not breaching.
  - Add the certificate `DaysToExpiry` alarm below `ServiceLimits.cert_expiry_alarm_days`.
  - Send both alarms to the alerts topic (data-model.md `Alerts`; research R8).

  Makes I-08, I-11 and I-12 pass.
- [X] T040 [US3] Implement `DeployAccessStack` in infra/a11y_infra/access_stack.py and add it to infra/app.py:
  - **OIDC provider:** for `token.actions.githubusercontent.com`.
  - **GitHub role:** trust with `StringEquals` on `aud = sts.amazonaws.com` and `sub = repo:mituller/accessibility-checker:environment:production`, and a maximum session of 1 hour.
  - **Role permissions:** `sts:AssumeRole` on the four `cdk-a11yaudit-*` roles, `lambda:GetAlias` and `lambda:UpdateAlias` on `a11y-audit:live`, and `cloudformation:DescribeStacks` on the two stacks.
  - **Execution policy:** the managed policy `A11yAuditCfnExecution`, limited exactly to the statements and wildcards in ADR-0005.
  - **Outputs:** the role ARN and policy ARN.

  ADR-0005; research R6, R7; makes I-14, I-15, I-16 and I-18 pass.
- [X] T041 [US3] Add the remaining pieces to scripts/deploy.py:
  - **Rollback:** when the check fails and a previous version exists, point `live` back to it with `lambda:UpdateAlias`, re-run the check, and exit 1. With no previous version, exit 2. If the rollback check also fails, say so and still exit 1.
  - **`--setup`:** bootstrap with qualifier `a11yaudit` and toolkit stack `A11yAuditToolkit`; deploy `A11yAuditDeployAccess`; re-bootstrap with `--cloudformation-execution-policies` set to the `A11yAuditCfnExecution` ARN; print `DEPLOY_ROLE_ARN`.
  - **`--destroy`:** `cdk destroy A11yAuditService`, then print the runbook's cleanup steps.

  Data-model.md `Deployment` (rollback target, rolled_back and failed states); research R5, R7, R12. Makes P-03, P-04, P-07 and P-08 pass.
- [X] T042 [US3] Update .github/workflows/ci.yml:
  - Job `check` (same name, so the ruleset's required check is unchanged) runs on `ubuntu-24.04-arm` with steps `uv sync --locked --all-groups` → ruff check → ruff format --check → pyright → `pytest` → `pytest -m container` → evals (comment: none) → `npm ci --prefix infra` → `npx --prefix infra cdk synth` with placeholder context.
  - Add job `deploy`:
    - Runs after `check` (`needs: check`), only `if: github.ref == 'refs/heads/main' && (github.event_name == 'push' || github.event_name == 'workflow_dispatch')`.
    - Runs on `ubuntu-24.04-arm`, like `check`, so `cdk deploy` builds the arm64 image natively instead of through emulation.
    - `environment: production`; `concurrency: {group: deploy-production, cancel-in-progress: false}`; `permissions: {id-token: write, contents: read}`.
    - Steps, in order: `actions/checkout`; `astral-sh/setup-uv`; `uv sync --locked --group infra`; `actions/setup-node` (Node 22, npm cache keyed on infra/package-lock.json); `npm ci --prefix infra`; `aws-actions/configure-aws-credentials` with `vars.DEPLOY_ROLE_ARN` and `vars.AWS_REGION`; then `uv run --group infra scripts/deploy.py`, with the `A11Y_*` environment set from the environment's secrets and vars.
    - Docker is already on the runner image; the job checks it with `docker version` before deploying.
  - Add `workflow_dispatch` to `on`.
  - Pin third-party actions by commit SHA.

  Research R6, R14; FR-007, FR-008.
- [X] T043 [US3] Run `uv run pytest`, `uv run pytest -m container`, ruff, pyright and `cdk synth` locally to reproduce the new CI sequence, and fix failures
- [ ] T044 [US3] *(owner)* Run `scripts/deploy.py --setup` with administrator credentials (replacing T024's default bootstrap policy with the scoped one), create the GitHub environment `production` (main only, secrets and variables per contracts/deployment-config.md), and confirm the deploy job succeeds on the first merge (quickstart §2 steps 2–4). Time the whole setup from the first command to the first successful automatic deploy and record it in the quickstart "Results" section (SC-005: under 45 minutes)
- [ ] T045 [US3] *(owner)* Validate quickstart scenarios 9 to 13 (logs and metrics, error alert, automatic deploy within 15 minutes, failed check rolls back, fork-PR trust) and record SC-008's 10 merges and their times in the quickstart "Results" section

**Checkpoint**: Merges deploy themselves, failures roll back, and the owner is alerted.

---

## Phase 6: Polish & Definition of Done

**Purpose**: Documentation, accessibility, cleanup and the constitution's definition of done

- [X] T046 [P] Write docs/deploy.md (owner runbook):
  - prerequisites, including the concurrency quota;
  - one-time setup, and setting up GitHub;
  - deploying by hand;
  - automatic deploys and what a failed one looks like;
  - rollback and the alias drift note;
  - offline and online;
  - changing the alert email;
  - removal, including emptying the bootstrap bucket and repository, deleting `A11yAuditToolkit` and `A11yAuditDeployAccess`, and the tag check;
  - troubleshooting (421, 429, cold start, certificate pending);
  - costs: the expected monthly cost, what each alert means, and the SC-010 result on whether rejected requests are billed.

  Write it with descriptive link text, ordered headings and tables with header rows (CR-002; research R11, R12).
- [X] T047 [P] Add a "Use the hosted server" section to README.md: the address placeholder (`https://a11y.<domain>/mcp`), an example `claude mcp add` command, the shared limits and that a demo may briefly see "too many requests", and a link to docs/deploy.md (CR-001, CR-002)
- [X] T048 [P] In specs/001-wcag-criterion-lookup/plan.md Complexity Tracking, note that the WF exception was closed by feature 002, and add a "Related" line to docs/adr/0001-hosting-on-lambda.md pointing to ADR-0002 (concurrency 10, as amended) and ADR-0004 (runtime adapter)
- [X] T049 Review every IAM statement in the synthesized templates against ADR-0005 (I-15 enforces it), confirm that no log line or workflow output contains the email, account ID or query text, and confirm the repo has no domain, zone ID or account ID (`git grep`) (Principle VI)
- [ ] T050 *(owner)* Check docs/deploy.md and the README section against WCAG 2.2 AA, including a VoiceOver read (quickstart scenario 16; CR-002, SC-007)
- [ ] T051 *(owner)* Run the quickstart §4 demo on the live address from a second computer. Then run scenario 15 (removal) and confirm the tag check is empty (SC-006). Run setup and a deploy again, and confirm `remote_check.py` passes at the same address (FR-009). Record both in the quickstart "Results" section. After the first full month, record the project's cost from Cost Explorer (filtered by tag `project=a11y-audit`) in the same section (SC-004: under $1)
- [X] T052 Run the full CI sequence locally once more, and mark all tasks done in specs/002-lambda-deployment/tasks.md

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none
- **Foundational (Phase 2)**: depends on Setup and blocks all stories
- **US1 (Phase 3)**: depends on Foundational
- **US2 (Phase 4)**: depends on Foundational. It edits `service_stack.py` after US1's T020, so it follows US1 in practice. Its live checks (T032) need US1's deployment (T024)
- **US3 (Phase 5)**: depends on Foundational. T041 extends `deploy.py` from T022 (US1) and T031 (US2), and T039 edits `service_stack.py` after T029. Live checks need US1 and US2 deployed
- **Polish (Phase 6)**: after the stories you're shipping

### Within Each Story

- Tests (marked ⚠️) first, and confirm they fail.
- `config` and `limits` → stack → scripts → CI → live validation.
- Tasks that edit the same file run in order: `service_stack.py` T020 → T029 → T039; `deploy.py` T022 → T031 → T041; `test_service_stack.py` T015 → T026 → T034; `test_deploy_script.py` T017 → T028 → T036; `test_check_scripts.py` T016 → T027.

### Parallel Opportunities

- **Setup:** T003, T004, T005 and T006.
- **Foundational:** T007, T009 and T010 together; then T008, then T011 and T012.
- **US1 tests:** T013 to T017 all touch different files. Implementation: T021 alongside T018–T020.
- **US2:** T026, T027 and T028 together; T030 alongside T029.
- **US3 tests:** T033 to T036 together. T037 and T040 can run alongside T039.
- **Polish:** T046, T047 and T048 together.

---

## Parallel Example: User Story 1

```bash
# Tests first, all in different files:
Task: "Write A-01–A-04 in tests/unit/test_app_http.py"
Task: "Write K-01–K-06 in tests/integration/test_container.py"
Task: "Write I-01 (minus concurrency), I-02, I-03, I-05–I-07, I-19 in tests/infra/test_service_stack.py"
Task: "Write Q-01–Q-04 in tests/unit/test_check_scripts.py"
Task: "Write P-01, P-02, P-05 in tests/unit/test_deploy_script.py"

# Then, in parallel where the files differ:
Task: "Stateless HTTP + allowed hosts in src/a11y_audit/server/app.py"
Task: "Implement scripts/remote_check.py"
```

## Parallel Example: User Story 3

```bash
Task: "O-03/O-08/O-09 in tests/unit/test_observability.py"
Task: "I-08, I-11, I-12 in tests/infra/test_service_stack.py"
Task: "I-14–I-16, I-18 in tests/infra/test_access_stack.py"
Task: "P-03, P-04, P-07, P-08 in tests/unit/test_deploy_script.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 only)

1. Phases 1 and 2.
2. Phase 3: the hosted server, deployed by hand.
3. **Stop and validate**: run `remote_check.py --full` from another computer. Keep the address private, because
   limits aren't active yet.

### Incremental Delivery

1. **US1:** the hosted server works (private demo).
2. **US2:** limits, budget and offline switch. Now it's safe to share the address.
3. **US3:** automatic deploys with rollback, CI synth, alerts and runbook. The feature is complete.
4. **Polish:** docs accessibility, the end-to-end demo and cleanup.

US2 is not optional for a public address: ADR-0002 depends on its limits. Ship US1 and US2 together if the
address will be shared before US3 is done.

---

## Notes

- `domain/` doesn't change. Feature 001's contract tests must pass unchanged after T037 and T038.
- Nothing that identifies the owner's account, domain, zone or email is committed. Tests use the plan's
  placeholder values.
- Owner tasks (T024, T025, T032, T044, T045, T050, T051) need AWS, GitHub or a screen reader. Code tasks can be
  completed and merged before them, but the feature is done only when they pass.
- Commit after each task or logical group. Open the PR only when CI passes.
