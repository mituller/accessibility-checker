# Feature Specification: Deploy the MCP Server to AWS

**Feature Branch**: `002-lambda-deployment`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "Deploy the MCP server to AWS Lambda"

## Scope Check *(mandatory)*

**What ships**: The existing MCP server (with its `get_criterion` tool from feature 001) running in the project owner's AWS account at a public HTTPS address. It has the access limits and budget alert decided in ADR-0002, and its infrastructure is defined in the repository so it can be created, updated and removed repeatably.

**Demo**: An AI agent on another computer is pointed at the public address, connects, and runs the feature 001 quickstart scenarios (for example "1.4.3", "contrast", "4.1.1") with the same results as a local run. The owner then shows the request in the logs and metrics, and shows that an 11th request in a fast burst is turned away with a "too many requests" answer.

**Out of scope**:

- New tools or changes to `get_criterion` behavior
- Sign-in, API keys or per-caller limits (ADR-0002: public, shared limits)
- Hosting choices other than ADR-0001 (serverless functions, packaged as a container image)
- Multiple environments (for example separate staging and production)
- Dashboards beyond the provider's standard log and metric views

## Clarifications

### Session 2026-12-09

- Q: Where is the DNS for the owner's domain hosted? → A: Route 53, in the same AWS account the server is deployed to. The deployment creates the address record and the certificate validation record on its own.
- Q: What happens when the post-deployment check fails? → A: The deployment rolls back automatically to the last version that passed the check, and the CI run is marked failed.
- Q: Besides the budget alert, should the owner be emailed when the live server fails between deployments? → A: Yes. Email the budget-alert address when any server error occurs within a 1-hour period ("too many requests" answers excluded), and when the HTTPS certificate is within 14 days of expiry.
- Q (cost review, after planning): How should the owner learn about runaway cost sooner than a $5 monthly alert? → A: Add an email when the address receives more than 1,000 requests in an hour, plus budget emails at $1 actual and $5 forecast spend. Don't keep a per-request access log. Measure during testing whether rejected ("too many requests") requests are billed.
- Q (owner, during deployment): Which subdomain should the public address use? → A: `a11y` (for example `a11y.<owner's domain>`), naming the service rather than the protocol. The path stays `/mcp`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Use the hosted server from any MCP client (Priority: P1)

A person demonstrating the project, or an AI agent anywhere on the internet, adds the server's public address to their MCP client and looks up WCAG criteria, without installing or running anything locally.

**Why this priority**: This is the point of deploying. It makes the server usable in demos and interviews from any machine.

**Independent Test**: From a computer that has never run the project, connect an MCP client to the public address and call `get_criterion` with "1.4.3". The answer matches a local run.

**Acceptance Scenarios**:

1. **Given** the server is deployed, **When** an MCP client connects to the public address over HTTPS, **Then** it lists exactly one tool, `get_criterion`, with the same description and schemas as a local run.
2. **Given** a connected client, **When** it runs the feature 001 quickstart scenarios 1 to 10, **Then** every outcome, structured result and text matches the local server's.
3. **Given** the server has been idle for hours, **When** a client connects, **Then** the first answer arrives within 10 seconds, and later answers in the same session within 1 second.
4. **Given** a client uses plain HTTP instead of HTTPS, **When** it tries to connect, **Then** the connection is refused or redirected; no MCP traffic is served unencrypted.

---

### User Story 2 - Owner is protected from runaway cost and abuse (Priority: P2)

The owner leaves the server running without watching it. If someone sends far more traffic than expected, the excess is turned away and the owner is warned before costs grow.

**Why this priority**: The server is public with no sign-in (ADR-0002), so these limits are the only protection. They must be in place before the address is shared.

**Independent Test**: Send 30 requests to the public address within 2 seconds. Most beyond the first 10 receive a "too many requests" answer, and a normal request 1 minute later succeeds. Check that the monthly budget alert exists with a $5 threshold and the owner's email as recipient.

**Acceptance Scenarios**:

1. **Given** the server is deployed, **When** more than 10 requests arrive at once, or more than 1 per second on average, **Then** the excess requests get a "too many requests" answer without running the server, and requests within the limit still succeed.
2. **Given** heavy traffic, **When** it continues, **Then** no more than 10 copies of the server run at the same time, and every request over the limits gets "too many requests", never a server error.
3. **Given** the month's spending for this project passes $1, or is forecast to pass $5, or passes $5, **When** the provider evaluates the budget, **Then** the owner receives an email alert each time.
4. **Given** the owner wants to stop all spending immediately, **When** they follow the documented "take offline" step, **Then** the public address stops serving requests within 5 minutes, without deleting the infrastructure.
5. **Given** someone floods the address, **When** it receives more than 1,000 requests within an hour, **Then** the owner receives an email within that hour, whether or not the requests were turned away.

---

### User Story 3 - Owner deploys, updates and observes the server repeatably (Priority: P3)

The owner changes the code, merges it, and gets the new version running at the same address, and can see what the live server is doing.

**Why this priority**: Without this, deployment is a one-time manual act that drifts from the repository. It builds on stories 1 and 2.

**Independent Test**: Make a visible change on a branch (for example a new line in the server's description), merge it, and without running anything else, see the change at the same public address within 15 minutes. Then find that call in the logs and in the latency and error metrics.

**Acceptance Scenarios**:

1. **Given** the repository, **When** the owner follows the documented deployment steps, **Then** all infrastructure is created or updated from the definitions in the repository, with no manual console changes.
2. **Given** a change is merged to the main branch, **When** CI passes, **Then** it is deployed automatically, the public address stays the same, and the new version is served within 15 minutes of the merge.
3. **Given** an automatic deployment fails (including the post-deployment check), **When** the owner looks at the main branch's CI, **Then** the failure is visible there, and the public address serves the last version that passed the post-deployment check (rolled back automatically if the new version had already gone live).
4. **Given** every pull request, **When** CI runs, **Then** it checks that the infrastructure definition is valid, after the existing lint, type check and test steps.
5. **Given** a deployed server, **When** a tool is called, **Then** the owner can find a structured log line for that call, and see latency and error counts for the tool, for at least the last 30 days.
6. **Given** the bundled WCAG data does not match its recorded hash, **When** a new version is deployed, **Then** the deployment fails or the previous version keeps serving; a broken version never answers requests.
7. **Given** the owner wants to remove the project from AWS, **When** they follow the documented removal step, **Then** no resources created by this project that cost money remain, and the domain's hosted zone keeps its other records.

---

### Edge Cases

- Burst limit reached during a legitimate demo: the client receives "too many requests"; retrying after a few seconds works. The README tells demo users this can happen.
- Request larger than the service accepts (for example a 1 MB tool call): rejected with an error, without crashing the server.
- The server fails to start in the cloud (for example the data hash check fails): callers get an error, the failure appears in the logs, and the previous version keeps serving if one exists.
- A request takes longer than the time limit: it is stopped and the caller gets an error; it is counted in the error metric and triggers the error alert (FR-014).
- The alert email address changes: it can be updated for the budget and operational alerts without redeploying the server.
- Deployment interrupted halfway: re-running the deployment completes it or rolls back to the previous working state.
- The post-deployment check fails: the public address goes back to the last version that passed the check within 5 minutes, and the failed version stays available for inspection but serves no traffic.
- The very first deployment fails its check: there is no earlier version to return to, so the service stays failed and the CI run shows it.
- Two merges land close together: deployments run one at a time, never in parallel. A deployment waiting behind a running one is replaced by any newer merge, so the most recent merge is the one that ends up live.
- The HTTPS certificate is close to expiry: it renews automatically; if renewal has not happened 14 days before expiry, the owner is emailed (FR-014).
- Someone opens a pull request from a fork: it cannot deploy or obtain cloud credentials; only merges to the main branch deploy.
- Someone floods the address far beyond the limits: the excess is turned away, the server's own cost stays capped by the limits, and the owner is emailed within the hour (FR-014). If turned-away requests turn out to be billed (SC-010), the owner can take the service offline (FR-011).
- Someone sends requests to paths other than the MCP endpoint: they get "not found", and these requests still count toward the shared limits.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The server MUST be reachable by MCP clients over HTTPS at a single public address, using the MCP Streamable HTTP transport, and MUST serve the same tools and responses as a local run.
- **FR-002**: The server MUST NOT require sign-in or keys (ADR-0002).
- **FR-003**: The service MUST limit all incoming requests together to an average of 1 per second, with bursts of up to 10, and answer requests over the limit with "too many requests" before the server runs (ADR-0002).
- **FR-004**: No more than 10 copies of the server MUST run at the same time, matching the burst limit so that requests within the limits never fail for lack of capacity (ADR-0002, amended).
- **FR-005**: A monthly budget MUST email the owner when the project's actual spending passes $1, when its forecast spending passes $5, and when its actual spending passes $5 (ADR-0002).
- **FR-006**: All cloud infrastructure MUST be defined in the repository and created, updated or removed by documented commands, without manual console changes.
- **FR-007**: CI MUST check that the infrastructure definition is valid on every pull request, as the last step after lint, type check and tests (constitution Development Workflow).
- **FR-008**: Each merge to the main branch MUST deploy automatically, after CI passes, without the owner running anything. The deployment MUST use short-lived credentials limited to deployment permissions; no long-lived cloud keys may be stored in the repository or its CI settings. The owner MUST also be able to run the same deployment by hand with a documented command, for the first setup and for recovery.
- **FR-009**: The public address MUST be a subdomain of a domain the owner already owns (for example `a11y.<owner's domain>`), with a valid HTTPS certificate that renews automatically. The address MUST stay the same across deployments and across removing and re-creating the service. The domain's DNS is hosted in Route 53 in the same AWS account, and the deployment creates the address record and the certificate's ownership-validation record itself, with no manual DNS steps. The domain name is supplied at deployment time, not hard-coded.
- **FR-010**: Each request MUST stop after at most 30 seconds, and the caller MUST get an error rather than waiting indefinitely.
- **FR-011**: The owner MUST be able to take the service offline without deleting it, and bring it back, with documented steps.
- **FR-012**: After each deployment, an automated check MUST call `get_criterion` with "1.4.3" at the public address and confirm a "found" answer. If the check fails, the public address MUST be switched back automatically to the last version that passed the check, within 5 minutes, and the CI run MUST be marked failed.
- **FR-013**: Logs MUST be kept for 30 days, then deleted. Only tool calls are logged; requests turned away before reaching the server are counted in metrics but not logged individually, so a flood cannot multiply log costs. Metrics (counts and timings only, no caller data) are kept for at least 30 days under the provider's fixed retention schedule, which cannot be shortened.
- **FR-014**: The owner MUST be emailed, at the same address as the budget alert, when (a) one or more server errors (failed tool calls or server-side error answers) occur within a 1-hour period, (b) the HTTPS certificate is within 14 days of expiry, or (c) the public address receives more than 1,000 requests, of any kind, within a 1-hour period. "Too many requests" answers MUST NOT trigger the error alert.

### Constitution-Derived Requirements *(mandatory: keep the ones that apply, mark others N/A with a reason)*

- **CR-001 (I)**: Tool responses are unchanged from feature 001, so they stay usable as plain text. Error answers added by this feature (for example "too many requests") say what happened in words.
- **CR-002 (I)**: The deployment and operations documentation (README section and runbook) conforms to WCAG 2.2 Level AA.
- **CR-003 (II)**: The deployed server serves the same bundled, hash-checked WCAG data as a local run; nothing is fetched at request time.
- **CR-004 (II)**: N/A. This feature adds no project-written guidance or model output.
- **CR-005 (III)**: N/A. This feature adds no audit findings.
- **CR-006 (III)**: N/A. Obsolete-criterion handling is unchanged from feature 001.
- **CR-007 (VI)**: The tools stay read-only. Each cloud component gets only the permissions it needs; any wildcard permission needs an ADR. Any secrets (for example deployment credentials) live in a managed secret store or are replaced by short-lived credentials; none appear in the repository, configuration files or logs.
- **CR-008 (VI)**: The service stores nothing about callers beyond the logs in FR-013, and logs exclude query text (unchanged from feature 001).
- **CR-009 (VII)**: Budget alert (FR-005); error and certificate-expiry email alerts (FR-014); the server scales to zero when idle; JSON logs with request ID and tool name; latency and error metrics per tool, visible in the provider's metric views.
- **CR-010 (V)**: N/A. The feature produces no LLM or model output. The existing contract tests keep running in CI, and the post-deployment check (FR-012) confirms the live server.

### Key Entities *(include if feature involves data)*

- **Deployment**: One version of the server running at the public address. Attributes: version (commit), time deployed, how it was started (automatic after merge, or by hand), result of the post-deployment check. The last deployment that passed the check is the rollback target.
- **Public address**: The owner's subdomain, its DNS records in the owner's existing hosted zone, and its HTTPS certificate.
- **Service limits**: The request rate (1 per second), burst size (10) and maximum concurrent copies (10) from ADR-0002.
- **Budget alert**: Monthly budget ($5) with three notifications ($1 actual, $5 forecast, $5 actual) and the recipient email address.
- **Operational alerts**: Server-error alert (1 or more in 1 hour), certificate-expiry alert (14 days) and traffic alert (more than 1,000 requests in 1 hour), sent to the budget alert's recipient.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From a computer that has never run the project, an MCP client connects to the public address and completes feature 001 quickstart scenarios 1 to 10 with results identical to a local run (10 of 10).
- **SC-002**: After hours of idle time, the first answer arrives within 10 seconds; later answers in the same session arrive within 1 second.
- **SC-003**: Of 30 requests sent within 2 seconds, including right after a cold start, no more than 13 succeed (the burst of 10, about 2 seconds of refill, and one request of tolerance for AWS's best-effort throttling) and every other one is turned away with "too many requests" (none with a server error); a request 1 minute later succeeds.
- **SC-004**: At expected traffic (1 to 2 sessions a day), the project costs under $1 a month; the budget alert is in place with a $5 threshold.
- **SC-005**: Starting from an AWS account that holds only the domain's existing hosted zone, the owner completes the one-time setup (including automatic deployment from GitHub and the custom address) and the first deployment by following the documentation in under 45 minutes.
- **SC-006**: After the documented removal step, no resources created by this project remain that cost money; the domain's pre-existing hosted zone is left untouched.
- **SC-007**: The deployment documentation meets WCAG 2.2 AA, and the end-to-end demo works.
- **SC-008**: After a merge to the main branch, the new version is live at the same address within 15 minutes, with no manual step (10 of 10 merges during the feature's testing).
- **SC-009**: When a server error is caused on purpose at the public address, the owner receives an alert email within 1 hour; a burst of 30 "too many requests" answers alone sends no email.
- **SC-010**: Whether API requests turned away with "too many requests" are billed is measured once during testing (about 1,000 such requests, compared with the billed request count the next day) and recorded in the runbook, so the cost of a flood is known rather than assumed.

## Assumptions

- The owner has an AWS account, administrator access for the first setup, and has chosen one region. The region, budget email address and domain name are supplied at deployment time and are not stored in the repository.
- The owner's domain is already a Route 53 hosted zone in the same AWS account, so the deployment can add the subdomain's records and validate the certificate itself. The deployment adds records only for its own subdomain and never changes other records in the zone.
- Automatic deployment needs a one-time setup that lets GitHub Actions act in the AWS account with short-lived credentials. That setup is part of this feature and is documented.
- Hosting follows ADR-0001 (serverless functions, packaged as a container image, behind a managed API front door) and access follows ADR-0002 (public, shared limits, $5 budget alert).
- Expected traffic is 1 to 2 sessions a day, so the cold start in SC-002 is the normal case, not an exception.
- The 30-second request limit (FR-010) is enough for `get_criterion`, which answers in milliseconds. ADR-0001's longer limit and larger memory were meant for the future page audit tool and are revisited with it.
- Log retention of 30 days balances troubleshooting against cost.
- The server keeps no session state between requests, so any copy can answer any request.
- A single environment is enough for a demo project. A separate test environment is out of scope.
