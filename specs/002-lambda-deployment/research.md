# Research: Deploy the MCP Server to AWS

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-09

Each section records a decision, why it was made, and what else was considered. Versions marked "pinned at
implementation" are resolved to the latest stable release when the task runs and locked in `uv.lock`,
`infra/package-lock.json` or the Dockerfile digest.

## R1. How FastMCP runs inside Lambda

**Decision**: Package the server as a container image that includes the **AWS Lambda Web Adapter**. The Web Adapter
is an AWS-maintained Lambda extension, copied into `/opt/extensions/` from
`public.ecr.aws/awsguru/aws-lambda-adapter`, pinned by digest. The image starts the existing entry point,
`a11y-audit --transport http --host 0.0.0.0 --port 8080`. The adapter turns each API Gateway event into an HTTP request to
`127.0.0.1:8080` and sends back the response.

Configuration:
- **Stateless JSON mode:** the HTTP transport runs with `stateless_http=True, json_response=True`, so any copy can answer any
  request and responses are plain JSON, not a server-sent event stream. API Gateway HTTP APIs buffer responses
  anyway. Both options exist in FastMCP 4.2.8 (`fastmcp/server/http.py`, `http_app(json_response=…, stateless_http=…)`).
- **Readiness check:** `AWS_LWA_READINESS_CHECK_PROTOCOL=tcp`. The adapter waits for the port to open, so no
  extra health route is needed.

**Rationale**:
- The same image runs unchanged on a laptop with `docker run`, so it can be tested in CI without Lambda emulation.
- No Lambda-specific code enters `src/` (Principle VIII), and the server keeps its normal lifespan.
- FastMCP's session manager needs its lifespan running, which a per-invocation adapter handles awkwardly.

**Alternatives considered**:
- **Mangum (ASGI-to-Lambda adapter):** it adds a runtime dependency and Lambda-specific code to the server layer,
  and it starts and stops the lifespan on every invocation.
- **Zip package with the Python runtime:** ADR-0001 chose a container image so the future audit tool can bundle
  Chromium. Changing the packaging now would mean changing it again later.
- **Lambda function URL instead of API Gateway:** it has no stage throttling (ADR-0002) and only partial
  custom-domain support.

## R2. Host-header protection behind the adapter

**Finding** (corrected during implementation): FastMCP 4.2.8 can wrap the HTTP app in
`HostOriginGuardMiddleware`, but its default setting, `http_host_origin_protection`, is `False`. The planning
version of this note assumed the default was "auto". In auto mode, the guard checks `Host` whenever the
connection comes from loopback, which is always the case behind the Web Adapter, so it would have rejected the
public host with 421. With the real default, the hosted server would have run with **no** DNS-rebinding
protection at all. Test A-03 caught this.

**Decision**: Set an explicit list of allowed hosts. The server reads `A11Y_ALLOWED_HOSTS`, a comma-separated
list. The infrastructure sets it to the public subdomain. When it is set, the server passes it to FastMCP as
`allowed_hosts` together with `host_origin_protection=True` (strict mode), so every request's `Host`, and
`Origin` if present, is checked. Requests naming any other host get 421. When the variable is not set, local runs
behave as before.

**Rationale**: This keeps DNS-rebinding protection on rather than off. The container integration test sends the
public `Host` header to prove it works.

**Alternatives considered**:
- **Turning host protection off:** this removes a security check (Principle VI).
- **Rewriting `Host` in the adapter:** the adapter doesn't support it, and it would hide the problem.

## R3. Public front door, limits and timeouts

**Decision**: An **API Gateway HTTP API** with one `$default` stage and one route, `ANY /mcp`, integrated with the
Lambda alias `live` (see R5). Settings:

| Setting | Value | Source |
|---|---|---|
| Stage default throttling | rate 1 request/s, burst 10 | ADR-0002, FR-003 |
| Default `execute-api` endpoint | disabled | FR-009: one stable address, and no way around the custom domain |
| Integration timeout | 29 s | FR-010; the most CDK accepts for HTTP API integrations (found during implementation) |
| Lambda timeout | 28 s | Ends before the integration, so the timeout is logged by the function |
| Lambda reserved concurrency | 10 | ADR-0002 (amended), FR-004: equals the burst, so Lambda never refuses a request API Gateway let through. A refusal would reach the caller as 5xx, not 429 |
| Lambda memory | 1024 MB | Faster cold start (CPU scales with memory); cost is negligible at 1–2 sessions a day |
| Architecture | arm64 | Cheaper per millisecond. Builds natively on Apple Silicon and on GitHub's free `ubuntu-24.04-arm` runners (public repo) |

Requests to any path other than `/mcp` get API Gateway's `404 {"message":"Not Found"}`. Throttling still counts
them. Requests over the limit get `429 {"message":"Too Many Requests"}` and never invoke the function.

**Plain HTTP (US1 scenario 4)**: Custom domains for API Gateway listen only on HTTPS (port 443), so a plain HTTP
connection is refused. The `.dev` top-level domain is also on browsers' HSTS preload list.

**Account quota risk**: Some new AWS accounts start with a Lambda concurrency quota of 10. AWS keeps at least
10 unreserved, so reserving 10 needs a quota of at least 20. The runbook checks the quota first
(`aws lambda get-account-settings`) and explains how to request the standard 1,000.

**ADR-0001 deviations**: 1024 MB memory and a 28 s timeout, instead of 2–3 GB and about 60 s. The spec
assumption covers this: those values were for the future audit tool, and it will revisit them.

## R4. Custom address and certificate (Route 53, Clarification Q1)

**Decision**:
- **Certificate:** an ACM certificate for `a11y.<domain>`, in the same region as the API (regional endpoint),
  validated by DNS. CDK's `CertificateValidation.from_dns(zone)` creates the validation record itself.
- **Domain:** an API Gateway custom domain name with an API mapping to the `$default` stage.
- **DNS:** a Route 53 `A` alias record (and `AAAA` record) for `a11y.<domain>`, pointing at the custom domain.
- **Hosted zone:** referenced with `HostedZone.from_hosted_zone_attributes(zone_id, zone_name)`, not
  `from_lookup`.

ACM renews DNS-validated certificates automatically about 60 days before they expire, as long as the
validation record stays in place.

**Rationale**:
- `from_lookup` writes the zone ID and domain into `cdk.context.json`, which would put the domain in the
  repository (spec Assumptions).
- Passing the zone ID and name at deployment time keeps them out of the repo, and lets `cdk synth` run in CI
  without AWS credentials.
- The stack only creates records named `a11y.<domain>` and the certificate's validation record. It never imports
  or changes other records in the zone (spec Assumptions).

**Alternatives considered**:
- **Edge-optimized endpoint:** it needs the certificate in us-east-1 and adds CloudFront, which isn't needed at
  this traffic.
- **CloudFront in front of the API:** more parts, and it adds nothing at this traffic.

## R5. Versions, alias and automatic rollback (Clarification Q2)

**Decision**: Every deployment publishes a new Lambda **version**, with the commit SHA in its description. The
`live` **alias** points at the version that serves traffic. API Gateway invokes the alias, never `$LATEST`.

The deploy script (`scripts/deploy.py`) does this:

1. Read the version `live` points to now. That is the rollback target. It is empty on the first deployment.
2. Run `cdk deploy`. CloudFormation updates the stack, publishes the new version and moves `live` to it. If the
   stack update fails, CloudFormation rolls the whole stack back itself.
3. Run the post-deployment check against the public address (R9), with retries to allow for the cold start.
4. If the check fails and there is a rollback target, point `live` back to it with `lambda:UpdateAlias`. Then
   run the check again to confirm, and exit with a failure. This takes seconds, well within the 5 minutes in
   FR-012.
5. If the check fails on the first deployment, there is no target. The script exits with a failure and the
   service stays down (spec edge case).

The failed version stays published but receives no traffic, so it can be inspected.

Pointing the alias back means CloudFormation's record of the alias no longer matches AWS. That is acceptable:
the next deployment from a fixed `main` sets the alias again. The runbook says so.

**Startup failures (US3 scenario 6)**: A data-hash mismatch makes the container exit during Lambda startup.
API Gateway then returns 5xx, the check fails and the alias rolls back. A broken version never keeps serving.

**Limit**: Rollback covers the function. A failure in the infrastructure itself, such as the API or the domain,
is rolled back by CloudFormation during step 2. An infrastructure change that deploys but breaks the API is
not rolled back automatically. The check still fails loudly, and the runbook covers re-deploying the previous
commit.

**Alternatives considered**:
- **CodeDeploy with a pre-traffic hook (test before switching):** this is Option C, which the owner declined.
- **Re-deploying the previous commit:** this takes 5–10 minutes and depends on the previous build.

## R6. Deployment from GitHub (Clarification spec Q1: automatic on merge)

**Decision**:
- **Where the deploy runs:** a `deploy` job in `.github/workflows/ci.yml`. It has `needs: check` and runs only on
  `push` to `main` or `workflow_dispatch`, in the GitHub environment `production`.
- **Environment protection:** the `production` environment allows deployments from `main` only.
- **Order:** `concurrency: {group: deploy-production, cancel-in-progress: false}` runs deployments one at a time. A
  newer queued run replaces an older queued one, so the later merge wins (spec edge case).
- **Credentials:** `aws-actions/configure-aws-credentials` with GitHub OIDC gets short-lived credentials, valid
  for one hour.
- **Who can assume the role:** the trust policy requires `token.actions.githubusercontent.com:aud = sts.amazonaws.com`
  and `sub = repo:<owner>@<owner-id>/<repo>@<repo-id>:environment:production`. A pull request from a fork can never match.
- **What the role can do:** assume this project's CDK bootstrap roles (R7), and `lambda:GetAlias` and
  `lambda:UpdateAlias` on this function (Lambda checks alias calls against the function's ARN), for rollback. Nothing else.
- **Manual deploys:** the owner runs `uv run --group infra scripts/deploy.py` with their own AWS credentials.
  This is the same script, for the first setup and for recovery (FR-008).

**Inputs**: These come from the GitHub environment (see [contracts/deployment-config.md](contracts/deployment-config.md)).
- **Secrets** (masked in the public repo's logs): `AWS_ACCOUNT_ID`, `ALERT_EMAIL`, `HOSTED_ZONE_ID`.
- **Variables:** `AWS_REGION`, `DOMAIN_NAME`, `SERVICE_ONLINE`, `DEPLOY_ROLE_ARN`.

**Rationale**:
- No long-lived keys exist anywhere (FR-008, CR-007).
- GitHub environments also record each deployment's commit, time, trigger and result. That is the Deployment
  entity, without building anything.

**Alternatives considered**:
- **A separate workflow triggered by `workflow_run`:** harder to read, and its runs show up apart from the
  commit's checks.
- **Access keys stored as secrets:** forbidden by FR-008.

## R7. Least-privilege deployment permissions (Principle VI)

**Decision**:
- **Separate bootstrap:** bootstrap CDK with a project-only qualifier, `a11yaudit`, and toolkit stack name
  `A11yAuditToolkit`. Bootstrap roles, the asset bucket and the image repository then belong to this project
  alone. They don't affect any other CDK app in the account, such as one for the owner's website.
- **Scoped execution policy:** bootstrap with `--cloudformation-execution-policies` pointing at a customer-managed
  policy, `A11yAuditCfnExecution`, instead of the default `AdministratorAccess`. The policy allows only the
  services this stack uses (Lambda, API Gateway, ACM, Route 53 record changes in the given zone, IAM for the
  function's own role, CloudWatch Logs and Alarms, SNS, Budgets, ECR read), with resource ARNs narrowed to
  `a11y-audit*` names where the service supports it.
- **Where these are defined:** the policy and the GitHub role live in a small second stack,
  `A11yAuditDeployAccess`, which the owner deploys once with administrator credentials.

Setup order (runbook):
1. `cdk bootstrap` with the default policy.
2. Deploy `A11yAuditDeployAccess`.
3. Re-run `cdk bootstrap` with the scoped policy.

Some actions don't support resource-level permissions and need `Resource: "*"`:
- `apigateway:*` on `arn:aws:apigateway:<region>::/*` (API Gateway's IAM model).
- `acm:RequestCertificate`.
- `budgets:*` on budget ARNs.
- Some `logs:` describe actions.

The constitution requires an ADR for any wildcard, so **[ADR-0005](../../docs/adr/0005-deploy-from-github-with-oidc.md)**
lists them all. An infrastructure test fails if a wildcard appears that isn't on that list.

**Alternatives considered**:
- **Default `AdministratorAccess` execution policy:** a constitution violation without an ADR, and too broad for a
  public repository's pipeline.
- **Sharing the default bootstrap:** changing its policy could break the owner's other CDK apps.

## R8. Logs, metrics, alerts and budget (FR-005, FR-013, FR-014, Clarification Q3)

**Logs**:
- **Function log group:** `/aws/lambda/a11y-audit`, retention 30 days, deleted when the stack is removed. The app
  already writes JSON lines to stderr, which Lambda sends to CloudWatch Logs.
- **Lambda log format:** stays Text, so Lambda doesn't wrap the JSON lines a second time.
- **No API Gateway access log.** It would write one line for every request, including each rejected one, so a
  flood of 100 requests/s for a month would write about 50 GB (about $25). API Gateway's own metrics (`Count`,
  `4xx`, `5xx`, `Latency`) already give request totals for free, and the function log records every tool call.
  Leaving it out also means no data about callers is stored at all (CR-008). It was dropped in the cost review.

**Metrics**:
- CloudWatch extracts the app's Embedded Metric Format lines from the function's log group automatically.
- This feature adds an empty dimension set to the EMF block (`Dimensions: [["tool"], []]`). That publishes an
  all-tools series, so alarms don't need updating when tools are added.
- **Metric retention cannot be set.** CloudWatch keeps metrics on a fixed schedule: 1-minute data for 15 days,
  5-minute data for 63 days, hourly data for 15 months. They contain only counts and timings, no caller data.
  FR-013 is reworded to match: logs 30 days, metrics on the provider's fixed schedule.

**Server errors vs. input errors**: In feature 001, the middleware counts every exception as an error, including a
rejected empty or too-long query. Under FR-014, that would email the owner whenever a caller mistypes.

Decision:
- The server layer raises `InvalidQueryError`, a subclass of FastMCP's `ToolError`, for `InputError`.
- The middleware records it with outcome `invalid_input` and `Errors = 0`.
- Only other exceptions count as `Errors`.

The tool's contract (message text, `isError`) is unchanged. Test O-08 covers this.

**Alerts**: All alerts go to one SNS topic, `a11y-audit-alerts`, with an email subscription to `ALERT_EMAIL`. The
owner confirms the subscription once. Changing the email means a deployment that updates only the subscription,
and no new function version (spec edge case).

| Alarm | Metric | Rule | Missing data |
|---|---|---|---|
| Server errors | Metric math: `AWS/ApiGateway 5xx` (ApiId, Stage) + `A11yAudit Errors` (no dimension) | Sum ≥ 1 over 1 hour | not breaching |
| Certificate expiry | `AWS/CertificateManager DaysToExpiry` (CertificateArn) | Minimum < 14 over 1 day | not breaching |
| Traffic | `AWS/ApiGateway Count` (ApiId, Stage): every request, including 429s and 404s | Sum > 1,000 over 1 hour | not breaching |

- **What counts as a server error:** a 429 is a 4xx, so it never counts (FR-014). A Lambda timeout, a startup
  failure or a crash reaches the caller as an API Gateway 5xx.
- **Budget:** an AWS Budgets monthly cost budget of $5 with three notifications through the SNS topic: actual
  cost > 20% ($1), forecast cost > 100% ($5), actual cost > 100% ($5). Budgets data can lag 8–24 hours, which is why
  the traffic alarm exists: it reports a flood within the hour. The topic policy allows `budgets.amazonaws.com` to publish. The topic uses no customer KMS key, so
  Budgets can publish to it; the alerts contain no secrets.
- **Budget scope:** the budget is filtered by the cost allocation tag `project = a11y-audit`, which is applied to
  every resource in the stack. The owner's website and hosted zone in the same account therefore don't set it
  off.
- **Tag activation:** activating the tag is one CLI command in the setup runbook
  (`aws ce update-cost-allocation-tags-status`). CloudFormation can't do it, and the tag can only be activated
  once tagged resources exist, which can take up to 24 hours.

**Cost estimate at 1–2 sessions a day (SC-004)**:
- Lambda, API Gateway and logs: well under $0.05.
- 4 alarm metrics (5xx, Errors, DaysToExpiry, Count): $0, within CloudWatch's 10 always-free alarm metrics,
  unless the account already uses them (then $0.40).
- Images in ECR: about $0.01–0.10. Deployments share the base layers, so each new image adds only a few MB.
- Budgets (first two budgets free) and SNS email: $0.
- **Total:** about $0.05–0.40 a month, under the $1 target.

**Flood cost (cost review)**: the limits cap the function's cost: at most about 2.6 million invocations a month,
mostly inside Lambda's free tier. Rejected requests still reach API Gateway. AWS's pricing says you pay for "API
calls you receive", and an AWS forum answer says throttled REST API requests aren't charged, but nothing settles
it for HTTP APIs. If they are billed, a sustained flood of 100 requests/s would cost about $260 a month.

Decisions:
- The traffic alarm reports any flood within an hour.
- The $1 and forecast budget alerts warn early.
- No access log, so a flood doesn't add log costs.
- SC-010 measures the billing once. During US2 testing, send about 1,000 requests that will be rejected, and the
  next day compare Cost Explorer's billed request count (usage type for HTTP API requests) with the number that
  succeeded. Dollar amounts that small round to $0.00, so the request count is what to compare.
- If rejected requests turn out to be billed, a follow-up feature adds an automatic shutdown: the traffic alarm
  triggers a small function that removes the custom domain's API mapping. It's not built now because it adds a
  component that may not be needed.

## R9. Post-deployment check and remote comparisons (FR-012, SC-001, SC-003)

**Decision**: `scripts/remote_check.py --url https://a11y.<domain>/mcp` connects with FastMCP's
`Client(StreamableHttpTransport(url))` and calls `get_criterion("1.4.3")`. It passes only if the outcome is
`found` and the number is `1.4.3`.

- **Retries:** up to 4 attempts, 5 s apart, with a 15 s timeout each, to allow for the cold start (SC-002 is 10 s).
- **Exit codes:** 0 when the check passes; 1 when it fails, with the reason in words.
- **Who runs it:** `deploy.py` (R5), and the owner by hand.
- **`--full`:** runs the feature 001 quickstart scenarios 1–10 against both the remote server and the in-process
  app, and compares outcome, structured content and text (SC-001).

`scripts/burst_check.py --url … --count 30 --seconds 2` sends requests at the same time and reports how many
succeeded and how many got 429. It then waits 60 s and sends one more request (SC-003). It runs only by hand,
because automated deploys shouldn't spend the shared limit.

**Rationale**: It uses the same MCP client library as the contract tests, adds no new dependency, and can be
tested against a local server.

## R10. Container image

**Decision**: A multi-stage `Dockerfile` at the repository root.

- **Build stage:** `python:3.12-slim-bookworm`, pinned by digest. It copies `uv` from `ghcr.io/astral-sh/uv`
  (pinned) and runs `uv sync --locked --no-dev --no-editable` into `/app/.venv`.
- **Runtime stage:** the same slim base. It copies the virtualenv and the Web Adapter binary into
  `/opt/extensions/lambda-adapter`.
- **Settings:** `ENV PORT=8080 AWS_LWA_READINESS_CHECK_PROTOCOL=tcp HOME=/tmp`. `HOME=/tmp` is needed because
  Lambda's filesystem is read-only except `/tmp`.
- **Process:** runs as a non-root user. `CMD ["a11y-audit", "--transport", "http", "--host", "0.0.0.0", "--port", "8080"]`.
- **`.dockerignore`:** keeps the image small and secret-free. It excludes `.git`, `.venv`, `node_modules`,
  `infra/cdk.out`, `specs/`, `tests/` and `.env*`.

The WCAG data is inside the package, so it ships in the image with its manifest. Startup checks the hash exactly
as it does locally (CR-003).

**Container test**: `tests/integration/test_container.py` (marker `container`, run in CI) does the following:
1. Builds the image.
2. Runs it with `--read-only --tmpfs /tmp` and `A11Y_ALLOWED_HOSTS=a11y.example.test`.
3. Connects with `Host: a11y.example.test` and calls `get_criterion("1.4.3")`.
4. Checks that a request with another `Host` gets 421.

**CI runner**: To test the arm64 image natively, the CI `check` job moves to `ubuntu-24.04-arm`. The job keeps
the name `check`, so the ruleset's required check is unchanged.

## R11. Taking the service offline (FR-011, US2 scenario 4)

**Decision**: When the deployment input `SERVICE_ONLINE` is `false`, the stack sets stage throttling to rate 0 and
burst 0, and sets reserved concurrency to 0. Every request then gets 429, and the function cannot run.

- **Going offline:** set the GitHub environment variable `SERVICE_ONLINE=false` and run the deploy workflow by hand
  (`workflow_dispatch`), or run `scripts/deploy.py --offline`. The change takes effect in about 1–2 minutes,
  within the 5-minute target.
- **Coming back:** set the variable to `true` and run the workflow again.
- **The post-deployment check is skipped while offline.**
- **Why a deployment input:** because it's an input, the next merge doesn't silently bring the service back
  online.

**Alternatives considered**:
- **`put-function-concurrency` from the CLI:** fast, but CloudFormation's record no longer matches AWS, and the
  next merge would undo it.
- **Deleting the API mapping:** this changes infrastructure, against "without deleting".

## R12. Removal (US3 scenario 7, SC-006)

**Decision**:
1. `scripts/deploy.py --destroy` runs `cdk destroy` on the service stack. Log groups have removal policy DESTROY,
   and the function, versions, API, domain, certificate, records, alarms, SNS topic and budget are deleted with
   it.
2. The runbook then empties and deletes the project's bootstrap image repository and bucket. They hold images,
   which cost money.
3. It deletes the `A11yAuditToolkit` and `A11yAuditDeployAccess` stacks.
4. It checks with `aws resourcegroupstaggingapi get-resources --tag-filters Key=project,Values=a11y-audit` that
   nothing tagged remains.

The hosted zone and its other records are never touched.

## R13. Infrastructure code layout and tests

**Decision**:
- **Location:** CDK app in `infra/`, Python, using `aws-cdk-lib` 2.x and `constructs` 10.x in a new `uv`
  dependency group `infra`. These never ship in the server image.
- **CDK CLI:** pinned in `infra/package.json` and `infra/package-lock.json`. CI and the owner run it with
  `npm ci --prefix infra` and `npx --prefix infra cdk …`.
- **Config:** `infra/a11y_infra/config.py` builds a validated `DeployConfig` from CDK context or environment
  variables, and fails with a clear message when a value is missing or malformed.
- **CI synth:** CI runs `cdk synth` with fixed placeholder values (`example.com`, a dummy zone ID, account
  `111111111111`). It needs no AWS credentials.

**Tests**: `tests/infra/` uses `aws_cdk.assertions.Template` to check every limit and setting in the spec (see
the Test Plan in plan.md). Ruff and pyright (strict) cover `infra/` and `scripts/` too.

## R14. CI pipeline order (constitution Development Workflow)

**Decision**: The `check` job runs, in order:
1. `uv sync --locked --all-groups`
2. ruff check and ruff format check
3. pyright
4. pytest: unit, contract, infra and integration tests, including the container test
5. Evaluations: N/A
6. `npm ci --prefix infra` and `cdk synth` with placeholder values

The `deploy` job runs after `check`, only on `main` (R6). This closes the WF exception recorded in feature 001.
