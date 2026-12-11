# ADR-0005: Deploy from GitHub with OIDC and a project-only, scoped CDK bootstrap

- **Status:** Accepted
- **Date:** 2026-12-09
- **Related:** ADR-0001 (hosting), ADR-0002 (public access), constitution Principle VI

## Context

Feature 002 deploys automatically on every merge to `main` (spec FR-008). The repository is public. The
constitution requires short-lived credentials or a managed secret store, least-privilege roles, and an ADR for
any wildcard permission.

By default, CDK deploys through a shared "bootstrap" in each account and region. Its CloudFormation execution
role has `AdministratorAccess`. The same AWS account also hosts the owner's website, which may use CDK too.

## Decision

1. **No stored keys.**
   - GitHub Actions gets one-hour AWS credentials through OpenID Connect.
   - The role's trust policy requires audience `sts.amazonaws.com` and subject
     `repo:<owner>@<owner-id>/<repo>@<repo-id>:environment:production`.
   - That is GitHub's immutable subject format, which this repository uses. The numeric IDs mean a renamed
     repository, or a new one re-created under the same name, can't match.
   - The `production` GitHub environment accepts deployments from `main` only, so pull requests, including those
     from forks, can never assume the role.
2. **A separate bootstrap for this project.**
   - It uses qualifier `a11yaudit` and stack name `A11yAuditToolkit`.
   - Its roles, asset bucket and image repository belong only to this project. Changing them can't affect
     another CDK app in the account.
3. **A scoped execution policy instead of `AdministratorAccess`.**
   - The bootstrap's CloudFormation execution role uses the customer-managed policy `A11yAuditCfnExecution`, defined
     in the `A11yAuditDeployAccess` stack.
   - The policy allows only the services the service stack uses.
   - It may create one service-linked role, `AWSServiceRoleForAPIGateway`, which AWS needs the first time an
     account gets an API Gateway custom domain. The statement names that role and only API Gateway's service.
4. **The GitHub role can do almost nothing itself.** It may:
   - assume this project's four bootstrap roles (deploy, file publishing, image publishing, lookup);
   - call `lambda:GetAlias` and `lambda:UpdateAlias` on the `a11y-audit` function, for rollback. Lambda checks alias
     calls against the function's ARN; the function has one alias, `live`;
   - call `cloudformation:DescribeStacks` on the project's stacks, to read outputs.

## Permitted wildcards

These are the only wildcards allowed. An infrastructure test (I-15) fails if any other policy statement uses `*`
in an action or resource.

| Policy | Statement | Wildcard | Why it can't be narrower |
|---|---|---|---|
| `A11yAuditCfnExecution` | API Gateway management | `apigateway:GET/POST/PUT/PATCH/DELETE` and `apigateway:TagResource/UntagResource` on `arn:aws:apigateway:<region>::/*` | API Gateway IDs are generated at creation, so the ARN can't be known in advance |
| `A11yAuditCfnExecution` | Certificate request | `acm:RequestCertificate`, `acm:DescribeCertificate`, `acm:ListCertificates` on `*` | ACM doesn't support resource-level permissions for request or list. Delete and tag are limited to `certificate/*` in the account and region |
| `A11yAuditCfnExecution` | Budgets | `budgets:ModifyBudget`, `budgets:ViewBudget` and the budget tag actions on `arn:aws:budgets::<account>:budget/a11y-audit*` | Narrowed by name. The trailing `*` covers CloudFormation's generated suffix |
| `A11yAuditCfnExecution` | Logs describe | `logs:DescribeLogGroups` on `*` | This action doesn't support resource-level permissions |
| `A11yAuditCfnExecution` | Route 53 change status | `route53:GetChange` on `arn:aws:route53:::change/*` | Change IDs are generated per request. Record changes themselves are limited to the given hosted zone |
| `A11yAuditCfnExecution` | Named resources | `lambda:*`, `logs:*`, `sns:*`, `cloudwatch:*Alarm*` (plus alarm tagging), `iam:*Role*` on ARNs ending in `a11y-audit*` or, for roles, `A11yAuditService*` | Narrowed by name prefix. CloudFormation adds a generated suffix to names |
| GitHub deploy role | Stack outputs | `cloudformation:DescribeStacks` on `stack/A11yAuditService/*` and `stack/A11yAuditDeployAccess/*` | A stack ARN ends in an ID generated when the stack is created |

## Consequences

- **Good:** a stolen GitHub token or a malicious pull request can't reach the AWS account. Even the deploy
  pipeline can't touch resources outside this project's names.
- **Good:** the owner's other CDK apps and the rest of the hosted zone are isolated from this project.
- **Bad:** the first setup takes three steps:
  1. bootstrap;
  2. deploy the access stack;
  3. bootstrap again with the scoped policy.

  `scripts/deploy.py --setup` runs them in order.
- **Bad:** each new AWS service a later feature adds needs the execution policy and this ADR's table updated.
  Test I-15 enforces this.
- **Revisit if:** the project gains a second environment or a second AWS account, or AWS adds resource-level
  permissions for the services listed above.
