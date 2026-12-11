# Deploying the hosted server

This runbook covers running the a11y-audit MCP server on AWS Lambda behind a custom address,
`https://a11y.<domain>/mcp`, with the scan page at `https://a11y.<domain>/`. It is for the owner of the
deployment, or anyone running their own copy. The design is in
[the feature 002 plan](../specs/002-lambda-deployment/plan.md), and the scanner's in
[the feature 004 plan](../specs/004-wcag-url-scan/plan.md). The decisions behind it are in
[ADR-0002, public access with throttling](adr/0002-public-access-with-throttling.md),
[ADR-0004, the Lambda Web Adapter](adr/0004-lambda-web-adapter.md),
[ADR-0005, deploying from GitHub with OIDC](adr/0005-deploy-from-github-with-oidc.md),
[ADR-0006, the web frontend](adr/0006-web-frontend.md),
[ADR-0007, scanning in Lambda](adr/0007-scanning-in-lambda.md) and
[ADR-0008, the scan limit in DynamoDB](adr/0008-scan-limit-in-dynamodb.md).

### What runs

- One Lambda function, `a11y-audit`, 2,048 MB, arm64, from one container image. It answers `POST /mcp` (both
  tools, `get_criterion` and `scan_page`) and `GET /` (the scan page).
- The image holds Chromium's headless shell and axe-core. Each scan starts its own browser, behind a proxy in
  the same process that refuses private, loopback and metadata addresses, and closes it when the scan ends.
- One DynamoDB table, `a11y-audit-scan-limit`, with one item: the start times of the last 10 scans and a count of
  today's scans. It keeps the shared limits of 10 scans a minute and 100 a day (UTC) across all copies of the
  function. The function may only read and write that item.
- `GET /robots.txt` asks all crawlers to stay out.

None of the values below (account, domain, hosted zone, email) are stored in the repository. You supply them each
time you deploy.

## 1. Prerequisites

| What | Why |
|---|---|
| An AWS account, and administrator credentials for the one-time setup (for example an SSO profile) | Setup creates the deploy role and the scoped execution policy |
| A Route 53 public hosted zone for your domain, in the same account | The certificate is validated, and the address published, in that zone. Nothing else in it is changed |
| A Lambda concurrency quota of at least 20 | The function reserves 10, and AWS requires 10 to stay unreserved |
| Docker, running, on an arm64 machine (or with arm64 emulation) | `cdk deploy` builds the arm64 image |
| `uv`, and Node.js 22 | `uv` runs the scripts. Node runs the pinned CDK CLI |

Check the concurrency quota. New accounts often start at 10:

```sh
aws lambda get-account-settings --query AccountLimit.ConcurrentExecutions
```

If it is below 20, ask for an increase in Service Quotas ("Concurrent executions" for AWS Lambda). This can take a
day.

Install the CDK CLI once per checkout:

```sh
npm ci --prefix infra
```

### Inputs

Export these before running any `scripts/deploy.py` command. The
[deployment inputs contract](../specs/002-lambda-deployment/contracts/deployment-config.md) gives the GitHub
names.

| Variable | Example form | Required |
|---|---|---|
| `A11Y_AWS_ACCOUNT` | 12 digits | Yes |
| `A11Y_AWS_REGION` | `us-east-1` | Yes |
| `A11Y_DOMAIN_NAME` | `example.com` | Yes |
| `A11Y_SUBDOMAIN` | `a11y` (the default) | No |
| `A11Y_HOSTED_ZONE_ID` | `Z` followed by letters and digits | Yes |
| `A11Y_ALERT_EMAIL` | your address for alerts | Yes |
| `A11Y_SERVICE_ONLINE` | `true` (the default) or `false` | No |

If an input is missing or malformed, the script stops before it touches AWS, names the input, and exits with
code 4. It never prints the email address.

## 2. One-time setup

1. With administrator credentials and the inputs exported, run:

   ```sh
   uv run --group infra scripts/deploy.py --setup
   ```

   This runs three steps:
   1. Bootstraps CDK for this project only (qualifier `a11yaudit`, stack `A11yAuditToolkit`). Another CDK app in
      the account, such as a website, is not affected. For the few minutes setup runs, CloudFormation uses
      administrator access, so it can create or update the access stack.
   2. Deploys `A11yAuditDeployAccess`, which holds the GitHub deploy role and the execution policy
      `A11yAuditCfnExecution`.
   3. Bootstraps again, so CloudFormation deploys with that scoped policy instead of administrator access.

   At the end it prints `DEPLOY_ROLE_ARN=…`. Setup is safe to run again, for example after the execution policy
   changes. It never changes the deployed service.

   If step 2 fails because GitHub's OIDC provider already exists in the account (an account can have only one),
   run the command again with `--existing-oidc-provider`.

2. Activate the cost allocation tag, so the budget counts only this project:

   ```sh
   aws ce update-cost-allocation-tags-status --cost-allocation-tags-status TagKey=project,Status=Active
   ```

   This works only once tagged resources exist, and can take up to 24 hours after the first deployment. Until
   then, the budget counts the whole account.

3. Deploy for the first time:

   ```sh
   uv run --group infra scripts/deploy.py
   ```

   The certificate is usually issued within a few minutes. The command waits for it.

4. Confirm the email from AWS Notifications, so that alerts reach you.

### Setting up GitHub

In the repository's **Settings**, open **Environments** and create `production`:

| Setting | Value |
|---|---|
| Deployment branches | `main` only |
| Secrets | `AWS_ACCOUNT_ID`, `HOSTED_ZONE_ID`, `ALERT_EMAIL` |
| Variables | `AWS_REGION`, `DOMAIN_NAME`, `SERVICE_ONLINE` (`true`), `DEPLOY_ROLE_ARN` (from setup); optionally `SUBDOMAIN` |

The deploy role trusts only this repository's `production` environment. Pull requests, including those from
forks, can't use it.

## 3. Deploying

### Automatic deploys

After a pull request merges into `main`, the `check` job (Python, infrastructure and container tests) and the
`web` job (the page's lint, type check, unit tests, build, and end-to-end tests in Chromium, Firefox, WebKit
and Edge) run, then the `deploy` job. The deploy job:

1. reads the version the `live` alias points to now;
2. runs `cdk deploy` with the merged commit as the version;
3. checks the public address with `scripts/remote_check.py`: the server lists both tools and looks up 1.4.3;
4. if that passes, checks the page: headless Chromium opens `https://a11y.<domain>/?url=https://a11y.<domain>/`,
   so the page scans its own address, and waits for the results. This uses one of the 10 scans a minute and one
   of the 100 a day (if the day's are used up, it passes with a warning);
5. if either check fails, points `live` back to the previous version and checks it again. A version older than
   the scan page gets only the tool check, with `get_criterion` alone.

Deployments run one at a time. If several merges queue up, the most recent one is deployed.

GitHub records each deployment (commit, time, result) under the repository's **Environments**, `production`.

### What a failed deploy looks like

The deploy job fails, GitHub marks the deployment failed, and the log ends with one of these:

| Exit code | Log says | What it means | What to do |
|---|---|---|---|
| 1 | "Rolled back: version N is live again" | The new version failed the tool check or the page check. The previous one is serving | Fix the problem and merge again. "Page check failed" in the log means the page check |
| 1 | "…but the previous version also failed the check" | Both versions fail. Something outside the function is wrong (domain, certificate, limits) | See [troubleshooting](#7-troubleshooting) |
| 2 | "there is no earlier version to go back to" | The first deployment failed its check. The service is down | Fix and deploy again, or take it offline |
| 3 | "the infrastructure update did not complete" | CloudFormation rolled the stack back. The previous version is still live | Read the stack events in the CloudFormation console |
| 4 | "Deployment inputs are not valid" | An input is missing or malformed. Nothing changed | Fix the GitHub secret or variable named in the log |

### Deploying by hand

With your own credentials and the inputs exported:

```sh
uv run --group infra scripts/deploy.py
```

It runs the same steps as the automatic deploy. With uncommitted changes, the version is recorded as
`local-<timestamp>` instead of a commit.

To check the live server at any time:

```sh
uv run scripts/remote_check.py --url https://a11y.<domain>/mcp --full
```

`--full` compares both tools' descriptions and schemas with your local copy and runs the lookup scenarios; it
never scans. To check the page too, add `--page` (needs `npm ci` and `npx playwright install chromium` in
`web/`; it uses one scan).

## 4. Rollback

Each deployment publishes a new Lambda version with the commit in its description. Old versions are kept. The
deploy script rolls back automatically when the check fails. To roll back by hand to a specific version:

```sh
aws lambda update-alias --function-name a11y-audit --name live --function-version <N>
```

List the versions and their commits with
`aws lambda list-versions-by-function --function-name a11y-audit --query "Versions[].[Version,Description]"`.

**Alias drift:** after a rollback, CloudFormation's record of the alias no longer matches AWS. That is expected.
The next deployment from `main` sets the alias again.

A rollback covers the function only. If an infrastructure change deploys but breaks the API, revert the commit
and let it deploy.

## 5. Taking the service offline and back online

Offline, every request gets "too many requests" (429) and the function can't run. Nothing is deleted.

| | Through GitHub | By hand |
|---|---|---|
| Go offline | Set `SERVICE_ONLINE` to `false`, then run the **CI** workflow on `main` with **Run workflow** | `uv run --group infra scripts/deploy.py --offline` |
| Come back online | Set `SERVICE_ONLINE` to `true`, then run the workflow again | `uv run --group infra scripts/deploy.py --online` |

The change takes effect within about 2 minutes. While offline, the post-deployment check is skipped. Because
`SERVICE_ONLINE` is a deployment input, the next merge keeps the service offline until you change it.

## 6. Changing the alert email

Update the `ALERT_EMAIL` secret (or `A11Y_ALERT_EMAIL`) and deploy. Only the email subscription changes. Confirm the
new subscription from the email AWS sends. The old address stops getting alerts.

## 7. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| 421 "Misdirected Request" | The request's Host header isn't the public address. The server only answers for `a11y.<domain>` | Use the custom address. The `execute-api` address is turned off on purpose |
| 429 "Too Many Requests" | The shared limit (1 request a second, bursts of 10) was reached, or the service is offline | Wait a few seconds and retry. Check `SERVICE_ONLINE` |
| The first request after a quiet period takes a few seconds | Cold start: Lambda is starting a new copy of the server | Nothing. `remote_check.py` retries for this reason |
| Right after the first deployment, the check reports "certificate name does not match" | The new address isn't serving its own certificate yet. This takes a few minutes | The first deployment waits up to 5 minutes for this. If it still fails, wait and run `uv run scripts/remote_check.py --url https://<host>/mcp`, then deploy again |
| The deploy waits a long time at the certificate | DNS validation is pending | Check that the hosted zone ID matches the domain, and that the domain's name servers are the zone's |
| The check fails with "could not reach the server" | DNS for the new address hasn't spread yet, or the custom domain isn't mapped | Wait a few minutes and run `remote_check.py` again |
| Setup step 2 fails on the OIDC provider | GitHub's provider already exists in the account | Run `--setup --existing-oidc-provider` |
| The deploy log says "Page check failed" | The page didn't show results for a scan of its own address: the page isn't served, the scan failed, or the scanner was busy | Open the address the log names in a browser. If the scanner was busy, wait a minute and run `remote_check.py --page`. Otherwise read the function logs for the `scan_page` line |
| Every scan fails with "a problem on our side", and the logs show `engine_error` with a browser launch error | Chromium can't start in the function: a missing system library, too little memory, or a changed flag | Run `docker build` and `docker run --read-only --tmpfs /tmp <image> a11y-audit --self-test` locally; it scans a test page with the real browser. Check the function's memory is 2,048 MB. "Target crashed" that passes locally means Chromium's zygote is back: Lambda refuses it, Docker doesn't. Keep `--no-zygote` in `browser.py` (ADR-0007) |
| Every scan fails with "a problem on our side", and the logs show `limit_unavailable` | The function can't read or write the scan-limit table: it was deleted, or the role lost its permission. Scans fail closed on purpose | Check that the table `a11y-audit-scan-limit` exists and that the function's environment has `A11Y_SCAN_LIMIT_TABLE`. Deploy again to restore both |
| Scans report "busy" | 10 scans started in the last minute, from anyone | Wait a minute. The limit is shared by the page and the MCP tool |
| Scans say "today's 100 scans" are used | The daily cap (FR-014a) is reached | Wait until midnight UTC. The deploy's page check still passes, with a warning that the scan itself wasn't checked; run `remote_check.py --page` the next day to check it |
| The page shows "The scan service isn't responding", and the browser console shows 403 from `/mcp` | The request's `Origin` isn't the page's own address. The server accepts browser requests only from `https://a11y.<domain>` | Open the page at the custom address, not the `execute-api` one or a copy served elsewhere |

Logs are in CloudWatch Logs, in `/aws/lambda/a11y-audit`, kept for 30 days. Each tool call is one JSON line with
its outcome and timing. The query text is never logged. A scan's line adds the reason, the host name (not for
refused addresses), the bytes loaded and the counts of failures; never the path, query, title or markup of the
page.

## 8. Costs and alerts

At one or two sessions a day, the service costs about $0.05 to $0.40 a month. Scans add little at demo use:
about 25 seconds at 2 GB each at most, and the scan-limit table costs under a cent a month (feature 004 research
R12). The daily cap of 100 scans bounds the worst case: if someone uses every scan every day, that's about 3,000
scans a month, roughly $0.40 to $2 of function time. Without the cap, keeping the minute's limit full all month
would cost roughly $60 to $290. The budget alerts at $1 and $5 still apply; if one fires, check the logs for
`scan_daily_limit` events. To change the cap, edit `scans_per_day` in `src/a11y_audit/domain/scan/limits.py` and
the daily message in `messages.py`. The [cost estimate in the
research notes](../specs/002-lambda-deployment/research.md#r8-logs-metrics-alerts-and-budget-fr-005-fr-013-fr-014-clarification-q3)
breaks this down.

All alerts arrive by email from the topic `a11y-audit-alerts`:

| Alert | Fires when | What to do |
|---|---|---|
| Budget, early warning | Actual spend this month passes $1 | Check Cost Explorer, filtered by tag `project=a11y-audit`. Something is using more than expected |
| Budget, forecast | AWS forecasts more than $5 this month | Look for a traffic flood. Consider taking the service offline |
| Budget, exceeded | Actual spend passes $5 | Take the service offline, then investigate |
| `a11y-audit-traffic` | More than 1,000 requests in an hour, refused ones included | Likely a flood or a misbehaving client. Watch the budget; take the service offline if it continues |
| `a11y-audit-server-errors` | Any server error (5xx) or failed tool call in an hour | Read the function logs. Refused (429) and invalid requests never count |
| `a11y-audit-certificate-expiry` | The certificate expires in under 14 days | ACM renews it by itself. This means renewal is stuck: check the validation record in the hosted zone |

Budget data can lag by 8 to 24 hours. The traffic alarm exists so that a flood is noticed within the hour.

**Are refused requests billed?** No, as far as measured so far (success criterion SC-010). On 2026-12-10 (UTC),
API Gateway counted 241 requests, 93 of them refused with 4xx. The bill shows 148 requests, exactly the number
that reached the function. Refused requests are free, so a flood's cost is capped by the limits: at most about
1 request a second gets through. A larger test (479 refused requests on 2026-12-11) will confirm this once that
day's bill is complete. Details are in the [quickstart results](../specs/002-lambda-deployment/quickstart.md).

## 9. Removing everything

1. Remove the service:

   ```sh
   uv run --group infra scripts/deploy.py --destroy
   ```

   This deletes the function and all its versions, the API, the custom address and its DNS records, the
   certificate, the alarms, the alert topic, the budget and the log group. The hosted zone and its other records
   are not touched.

Run the steps in this order. The access stack and the service stack are deleted through the toolkit's
CloudFormation role, so the toolkit has to go last. Replace `<account>` and `<region>` throughout.

2. Give the toolkit's CloudFormation role administrator access again. The scoped policy can't delete the GitHub
   role or itself. Run this from the repository root, where CDK needs no app:

   ```sh
   npx --prefix infra cdk bootstrap aws://<account>/<region> --qualifier a11yaudit --toolkit-stack-name A11yAuditToolkit --cloudformation-execution-policies arn:aws:iam::aws:policy/AdministratorAccess
   ```

3. Delete the access stack, and wait for it to finish:

   ```sh
   aws cloudformation delete-stack --stack-name A11yAuditDeployAccess
   aws cloudformation wait stack-delete-complete --stack-name A11yAuditDeployAccess
   ```

   If setup created GitHub's OIDC provider, this deletes it too. Check first that no other project in the
   account uses it. With `--existing-oidc-provider`, the provider is kept.

4. Empty and delete the bootstrap image repository and bucket. They hold images, which cost money:

   ```sh
   aws ecr delete-repository --force --repository-name cdk-a11yaudit-container-assets-<account>-<region>
   uv run --group infra python -c "import boto3; boto3.resource('s3').Bucket('cdk-a11yaudit-assets-<account>-<region>').object_versions.delete()"
   aws s3api delete-bucket --bucket cdk-a11yaudit-assets-<account>-<region>
   ```

5. Delete the toolkit stack:

   ```sh
   aws cloudformation delete-stack --stack-name A11yAuditToolkit
   aws cloudformation wait stack-delete-complete --stack-name A11yAuditToolkit
   ```

6. Confirm nothing tagged is left. The list should be empty:

   ```sh
   aws resourcegroupstaggingapi get-resources --tag-filters Key=project,Values=a11y-audit
   ```

   One record stays in the hosted zone: the certificate's validation CNAME, `_<hash>.a11y.<domain>`.
   CloudFormation creates it but never deletes it. It costs nothing, and a later deploy reuses it. Delete it in
   Route 53 if you won't deploy again.

7. In GitHub, delete the `production` environment, or keep it to deploy again later. While the stacks are gone,
   a merge to `main` runs a deploy that fails, and nothing else happens.

To start again later, run setup and a deploy again. The address stays the same.
