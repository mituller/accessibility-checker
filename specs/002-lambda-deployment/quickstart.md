# Quickstart: Deploy and Validate the Hosted Server

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Inputs and commands**: [contracts/deployment-config.md](contracts/deployment-config.md)

This guide proves the feature works end to end. The owner-facing runbook (`docs/deploy.md`) is written during
implementation and must meet WCAG 2.2 AA (CR-002).

## Prerequisites

- An AWS account. Its Route 53 hosted zone for your domain must be in that account, and you need administrator
  access for setup.
- The account's Lambda concurrency quota must be at least 20. Check with
  `aws lambda get-account-settings --query AccountLimit.ConcurrentExecutions`. If it shows 10, request 1,000 in
  Service Quotas ([research R3](research.md#r3-public-front-door-limits-and-timeouts)).
- `uv`, Node.js 22 or later, Docker, and the AWS CLI v2, signed in with your own credentials.
- Admin access to the GitHub repository's settings.

## 1. Local checks (no AWS)

```sh
uv sync --locked --all-groups
uv run ruff check . && uv run ruff format --check . && uv run pyright
uv run pytest                      # unit, contract, infra assertions
uv run pytest -m container         # builds the image and calls it with the public Host header
npm ci --prefix infra
npx --prefix infra cdk synth -c account=111111111111 -c region=us-east-1 \
  -c domainName=example.com -c hostedZoneId=Z0000000000000 -c alertEmail=alerts@example.com
```

**Expected:** everything passes. `cdk synth` prints two stacks, `A11yAuditDeployAccess` and `A11yAuditService`.

## 2. One-time setup (target: under 45 minutes in total, SC-005)

1. Export the `A11Y_*` inputs from the contract for your account, region, domain, zone and email.
2. Run `uv run --group infra scripts/deploy.py --setup`. It prints `DEPLOY_ROLE_ARN`.
3. Activate the cost allocation tag. The runbook has the command. It may only succeed up to 24 hours after the
   first deployment, and the budget works without it, just unfiltered until then.
4. In GitHub, go to Settings, then Environments, and create `production`.
   - Set the deployment branches to `main` only.
   - Add the secrets `AWS_ACCOUNT_ID`, `HOSTED_ZONE_ID` and `ALERT_EMAIL`.
   - Add the variables `AWS_REGION`, `DOMAIN_NAME`, `SERVICE_ONLINE=true` and `DEPLOY_ROLE_ARN`.
5. Run `uv run --group infra scripts/deploy.py` for the first deployment.
   **Expected:** the certificate is issued in a few minutes, the check passes, and the exit code is 0.
6. Confirm the email from AWS Notifications to subscribe to alerts.

## 3. Validation scenarios

Below, `URL=https://a11y.<your domain>/mcp`.

| # | Scenario | Command or action | Expected | Checks |
|---|---|---|---|---|
| 1 | Hosted server matches local | From another computer: `uv run scripts/remote_check.py --url $URL --full` | 10 of 10 scenarios identical | US1, SC-001 |
| 2 | Cold start | Wait 1 hour or more, then time `remote_check.py --url $URL` | First answer ≤ 10 s; next ≤ 1 s | SC-002 |
| 3 | Any MCP client | Add `$URL` to an MCP client (for example Claude Code: `claude mcp add --transport http a11y $URL`), then ask it to look up 1.4.3 | The tool is listed; the answer quotes the W3C text | US1 |
| 4 | No plain HTTP | `curl -v http://a11y.<domain>/mcp` | Connection refused or failed; no MCP response | US1 #4 |
| 5 | Limits | `uv run scripts/burst_check.py --url $URL` | Run it once right after 1 hour idle (cold). ≤ 13 succeeded, every other request got 429 (no 5xx), and the request after 60 s succeeded | US2, SC-003 |
| 6 | Other paths | `curl -s https://a11y.<domain>/` | 404 `{"message":"Not Found"}` | Edge cases |
| 7 | Concurrency cap | AWS console or `aws lambda get-function-concurrency` | Reserved concurrency 10 | FR-004 |
| 8 | Budget | `aws budgets describe-budgets --account-id …` and `aws budgets describe-notifications-for-budget …` | One $5 monthly budget with three notifications ($1 actual, $5 forecast, $5 actual) to the alerts topic | FR-005, SC-004 |
| 9 | Logs and metrics | CloudWatch Logs Insights on `/aws/lambda/a11y-audit`: `filter event="tool_call"`. Metrics: `A11yAudit` › `Latency`, `Errors` | A line for each call from scenario 1, with no query text; metrics visible; retention 30 days | US3 #5, FR-013 |
| 10 | Error alert | Watch your inbox during scenario 12: the broken version answers the check with 5xx. Also check after scenario 5 | An email within 1 hour of scenario 12. None after scenario 5's 429s | FR-014, SC-009 |
| 11 | Automatic deploy | Merge a PR that adds a line to the server's `INSTRUCTIONS` | Live within 15 minutes; the instructions a client receives when it connects show the line; the GitHub deployment shows success | US3 #2, SC-008 |
| 12 | Failed check rolls back | On a throwaway branch, make the server exit at startup only when `AWS_LAMBDA_FUNCTION_NAME` is set; merge it, then merge its revert. (A broken data hash or container fails CI, so it never deploys) | The deploy job fails; `$URL` answers with the previous version again; the alias shows the old version | US3 #3 and #6, FR-012 |
| 13 | Fork PRs cannot deploy | Check the role's trust policy, and the infra test `I-14` | `sub` is limited to `environment:production` | Edge cases |
| 14 | Offline and back | Set `SERVICE_ONLINE=false` and run Deploy by hand; time it; then set it back to `true` | All requests get 429 within 5 minutes; normal again after re-enabling | US2 #4, FR-011 |
| 15 | Removal | `scripts/deploy.py --destroy` plus the runbook cleanup; then `aws resourcegroupstaggingapi get-resources --tag-filters Key=project,Values=a11y-audit` | Empty list; the hosted zone's other records are unchanged | US3 #7, SC-006 |
| 16 | Docs accessibility | Check `docs/deploy.md` and the README section: heading order, link text, code blocks, tables with headers; read them with VoiceOver | Meets WCAG 2.2 AA | CR-002, SC-007 |
| 17 | Traffic alert | Run `burst_check.py --count 1100 --seconds 600` (about 1,100 requests over 10 minutes) | An email within the hour. Scenario 5 alone (30 requests) sends none | FR-014 |
| 18 | Are rejected requests billed? | Use scenario 17's requests: note how many succeeded. The next day, open Cost Explorer, filter to API Gateway, group by usage type, and read the billed request count | Record whether the count is close to the successes (not billed) or the total (billed) in `docs/deploy.md`. If billed, plan the automatic shutdown follow-up | SC-010 |

Scenarios 12 and 15 change live resources. Run 12 only during the feature's testing. Run 15 last (task T051),
then run setup and a deploy again: the service comes back at the same address (FR-009).

## 4. Demo script (about 3 minutes)

1. On a computer that has never run the project, add `$URL` to an MCP client.
2. Look up "1.4.3", then "contrast", then "4.1.1". Point out the exact W3C text, the multiple-match list and the
   obsolete status.
3. In CloudWatch, show the `tool_call` lines and the `Latency` metric for those calls.
4. Run `burst_check.py` and show the 429 answers, then show the next request succeeding.

## 5. Results

Recorded against `https://a11y.<domain>/mcp`, region us-east-1. Scenarios not listed have not been run yet.

### 2026-12-10, first deployment

| # | Result | Notes |
|---|---|---|
| 1 | Pass | Tool listing and 10 of 10 scenarios identical. Run from the development computer, not a second one |
| 2 | Pass | After 88 minutes idle, the whole check took 2.8 s, including starting Python; the logs show a cold start. Warm requests afterwards took 0.24 to 0.26 s |
| 3 | Pass | 2026-12-11, Claude Code 2.1.341 in a one-off run with the address in a temporary MCP config: it listed the one tool, `get_criterion`, and its answer for 1.4.3 quoted the W3C text word for word, with the Understanding link |
| 4 | Pass | Port 80 refuses the connection; no MCP response |
| 5 | Pass, with the limit changed from 12 to 13 | Three warm runs: 13 succeeded and 17 got 429 each time. The cold run, right after scenario 2: 11 succeeded and 19 got 429. No 5xx in any run, and the request after 60 s always succeeded. Stage limits read back as rate 1, burst 10 |
| 6 | Pass | 404 `{"message":"Not Found"}` |
| 7 | Pass | Reserved concurrency 10 |
| 8 | Pass | `a11y-audit-monthly`: $5 monthly, notifications at 20% actual, 100% forecast and 100% actual, sent to the alerts topic. The alert email subscription is confirmed |
| 9 | Pass | `tool_call` lines for each call (found, not_found, multiple_matches, invalid_input), no query text in them; `A11yAudit` metrics `Latency` and `Errors`, by tool and overall; log retention 30 days |
| 10 | Pass | No alert after scenario 5's 429s: all three alarms stayed OK. During scenario 12, `a11y-audit-server-errors` went to ALARM at 00:38 UTC, about 2 minutes after the deploy job started |
| 11 | Pass | PR #12 added a line to `INSTRUCTIONS`: merged 07:01:48 UTC on 2026-12-11, live with a passing check at 07:04:39 (2 min 51 s), and a client connecting to the live address received the new line. SC-008, merges that deployed themselves, from merge to a passing check: #5 2 min 22 s, #6 2 min 6 s, #8 2 min 33 s, #9 2 min 1 s, #10 2 min 15 s, #11 2 min 17 s, #12 2 min 51 s, #13 2 min 8 s, #14 2 min 15 s, #15 3 min 5 s. SC-008 passes: 10 of 10 within 15 minutes, the slowest 3 min 5 s |
| 12 | Pass | PR #7 (the drill) deployed version 7, which failed the check 4 times. `deploy.py`, running as the GitHub role, pointed `live` back to version 6, and the second check passed. The job ended failed, as designed. PR #8 reverted the drill and deployed version 8 |
| 13 | Pass | The role trusts only `repo:<owner>@<owner-id>/<repo>@<repo-id>:environment:production` (GitHub's immutable subject) and audience `sts.amazonaws.com`. Two deploys from `main` assumed it |
| 14 | Pass | `SERVICE_ONLINE=false` and the workflow run by hand on 2026-12-11: the first 429 came 108 s after starting the run, and the run finished at 127 s. Then 10 of 10 requests got 429; the stage limits read back as rate 0, burst 0. With `SERVICE_ONLINE=true` and another run, the service passed its check 109 s after starting; limits back to rate 1, burst 10 |
| 15 | Pass, after fixing the runbook's order | 2026-12-11, 15:16:34 to 15:21:01 UTC (about 4.5 minutes): the service stack, then the access stack after bootstrapping with administrator access again, then the image repository and bucket, then the toolkit. The tag check was empty; no stacks, function, log group, API, domain, certificate, topic, alarms, budget, roles or policy were left. The shared GitHub OIDC provider was kept. The hosted zone's other records were unchanged; only the certificate's validation CNAME stayed, which CloudFormation never deletes. The runbook's old order (toolkit before access stack) would have left the access stack undeletable, so docs/deploy.md and the script's cleanup list now give the working order |
| 16 | Pass | 2026-12-11. Structure, checked on the HTML GitHub renders: one main heading and no skipped levels; all 12 links descriptive; all 8 tables with header rows; all 19 code blocks marked with a language; no images; no instructions that rely on position or color. VoiceOver in Safari: headings, links, tables and code blocks all read fine. The README now explains "a11y" in its first sentence (PR #15) |
| 17 | Pass | 2026-12-11, 05:19:40 to 05:34:48 UTC: 1,100 requests over 10 minutes; 621 succeeded and 479 got 429, and the request after the pause succeeded (the script reports "failed" because more than 13 succeeded, as expected over 10 minutes). `a11y-audit-traffic` went to ALARM at 05:33 UTC, about 14 minutes after the start |
| 18 | Partly: not billed so far | 2026-12-10 (UTC), complete: API Gateway counted 241 requests, 93 of them 4xx (mostly 429 from the burst runs, 0 5xx); the function ran 148 times; Cost Explorer bills `USE1-ApiGatewayHttpRequest` 148, an exact match, so refused requests are not billed. 2026-12-11 (the traffic test, 479 refused) showed only 17 billed requests on the morning of 2026-12-11, so that day's bill wasn't complete yet; read it again on 2026-12-12 to confirm with about 1,000 refused requests |

Findings from bringing the service up, each fixed:

- The scoped CloudFormation policy also needed the API Gateway and Budgets tag actions, and creating the API
  Gateway service-linked role (the first custom domain in an account creates it).
- Setup has to bootstrap with administrator access first, or a rerun can't update the scoped policy.
- A new custom domain takes a few minutes to serve its certificate, so the first deployment's check now waits up
  to 5 minutes.
- The GitHub role needs its alias permissions on the function's ARN, and has to trust GitHub's immutable subject.
- SC-003's limit is 13, not 12: AWS applies throttling on a best-effort basis, and 13 succeeded on every run.

### 2026-12-11, demo rehearsal

The §4 demo, rehearsed from the development computer, not a second one, before the removal (scenario 15):

1. A Claude Code run with only the address in a temporary MCP config looked up "1.4.3" (quoted the W3C text
   exactly), "contrast" (listed 1.4.3, 1.4.6 and 1.4.11) and "4.1.1" (obsolete, removed in WCAG 2.2, with the
   W3C's reason).
2. CloudWatch Logs Insights showed a `tool_call` line for each lookup with its outcome and latency (1.4 to 2.5
   ms), and no query text; the `Latency` metric showed the same calls.
3. `burst_check.py`: 13 of 30 succeeded, 17 got 429, and the request after the pause succeeded.

### 2026-12-11, setup and deploy from scratch (SC-005, FR-009)

After scenario 15, `deploy.py --setup --existing-oidc-provider` and then `deploy.py`, run by the owner:

- Setup started at about 15:32:30 UTC (the toolkit stack was created at 15:32:32). The access stack was done
  at 15:33:40 and step 3's scoped bootstrap at 15:34:39.
- The service stack finished at 15:37:11. The certificate validated in 32 s, because the validation record from
  the first deployment was still in the hosted zone. The check then passed.
- About 5 to 6 minutes of commands in all, well under 45 minutes. This timing leaves out creating the GitHub
  `production` environment (kept from the first setup) and reading the runbook, which SC-005 includes. Both are
  short next to the 45 minutes.
- Afterwards, `remote_check.py --full` passed at the same address (FR-009): the tool listing and all 10 scenarios
  match a local run. The alert subscription was confirmed again, all three alarms were OK, and the budget was
  back.
