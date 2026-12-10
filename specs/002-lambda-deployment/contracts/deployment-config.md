# Contract: Deployment Inputs and Commands

**Feature**: [../spec.md](../spec.md) | **Data model**: [DeployConfig](../data-model.md#deployconfig) | **Research**: [R6](../research.md#r6-deployment-from-github-clarification-spec-q1-automatic-on-merge), [R11](../research.md#r11-taking-the-service-offline-fr-011-us2-scenario-4), [R12](../research.md#r12-removal-us3-scenario-7-sc-006)

None of these values are committed to the repository.

## Inputs

| DeployConfig field | Environment variable (manual) | GitHub environment `production` | Kind |
|---|---|---|---|
| `account` | `A11Y_AWS_ACCOUNT` | `AWS_ACCOUNT_ID` | secret (masked in public logs) |
| `region` | `A11Y_AWS_REGION` | `AWS_REGION` | variable |
| `domain_name` | `A11Y_DOMAIN_NAME` | `DOMAIN_NAME` | variable |
| `subdomain` | `A11Y_SUBDOMAIN` (optional, default `a11y`) | `SUBDOMAIN` (optional) | variable |
| `hosted_zone_id` | `A11Y_HOSTED_ZONE_ID` | `HOSTED_ZONE_ID` | secret |
| `alert_email` | `A11Y_ALERT_EMAIL` | `ALERT_EMAIL` | secret |
| `service_online` | `A11Y_SERVICE_ONLINE` (optional, default `true`) | `SERVICE_ONLINE` | variable |
| — | — | `DEPLOY_ROLE_ARN` (output of the access stack) | variable |

If an input is missing or malformed, the deployment stops before it touches AWS. The error names the field and
the expected form, and never prints the email address.

## Commands

All commands run from the repository root. Manual commands use the owner's own AWS credentials (for example an
SSO profile).

| Purpose | Command | Notes |
|---|---|---|
| One-time setup | `uv run --group infra scripts/deploy.py --setup` | Bootstraps with the project qualifier, deploys the access stack, re-bootstraps with the scoped policy, and prints the `DEPLOY_ROLE_ARN` to set in GitHub. Needs administrator credentials |
| Deploy by hand | `uv run --group infra scripts/deploy.py` | The same steps as the automatic deploy: deploy, check, roll back on failure |
| Take offline / online | Set `SERVICE_ONLINE` and run the **Deploy** workflow by hand, or `scripts/deploy.py --offline` / `--online` | Effective within 5 minutes |
| Check the live server | `uv run scripts/remote_check.py --url https://<host>/mcp [--full]` | Exit 0 = pass. `--full` compares quickstart scenarios 1–10 with a local run |
| Check the limits | `uv run scripts/burst_check.py --url https://<host>/mcp` | Manual only (SC-003) |
| Remove everything | `uv run --group infra scripts/deploy.py --destroy`, then the cleanup steps in the runbook | Leaves the hosted zone untouched |
| Validate infrastructure (CI) | `npx --prefix infra cdk synth` with placeholder context | No AWS credentials |

## `deploy.py` exit codes

| Code | Meaning |
|---|---|
| 0 | Deployed and the check passed, or the service was taken offline successfully |
| 1 | The check failed and the service was rolled back to the previous version |
| 2 | The check failed and there was no version to roll back to (first deployment) |
| 3 | The infrastructure deployment failed (CloudFormation rolled back; the previous version is still live) |
| 4 | Input validation failed (nothing changed) |

## Automatic deployment (GitHub Actions)

- **When it runs:** after the `check` job passes, on `push` to `main`, or by hand with `workflow_dispatch`.
- **Environment:** `production`, which allows the `main` branch only.
- **Concurrency:** group `deploy-production`, one deployment at a time, and the newest queued run wins.
- **Credentials:** OIDC role `DEPLOY_ROLE_ARN`. Its trust is limited to
  `repo:<owner>@<owner-id>/<repo>@<repo-id>:environment:production`.
- **Result:** the job fails, and GitHub marks the deployment failed, when `deploy.py` exits with anything but 0.
