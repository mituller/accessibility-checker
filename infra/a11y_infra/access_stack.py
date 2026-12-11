"""Deploy access: GitHub's OIDC role and the scoped CloudFormation execution policy (ADR-0005; research R6, R7).

The owner deploys this stack once, with administrator credentials, through `scripts/deploy.py --setup`. Every
wildcard below is listed in ADR-0005, and test I-15 fails on any other.
"""

from typing import Any

from aws_cdk import CfnOutput, Duration, Stack
from aws_cdk import aws_iam as iam
from constructs import Construct

from a11y_infra.config import DeployConfig
from a11y_infra.service_stack import SCAN_LIMIT_TABLE_NAME

ACCESS_STACK_NAME = "A11yAuditDeployAccess"
EXECUTION_POLICY_NAME = "A11yAuditCfnExecution"
GITHUB_ROLE_NAME = "A11yAuditGitHubDeploy"
GITHUB_REPOSITORY = "mituller/accessibility-checker"
# The repository uses GitHub's immutable OIDC subject: owner and repository carry their numeric IDs, so a renamed
# repository, or a new one re-created under the same name, cannot match. Check with
# `gh api repos/mituller/accessibility-checker/actions/oidc/customization/sub`.
GITHUB_SUBJECT_REPOSITORY = "mituller@203721/accessibility-checker@1490325794"
GITHUB_ENVIRONMENT = "production"
GITHUB_OIDC_HOST = "token.actions.githubusercontent.com"
BOOTSTRAP_ROLES = ("deploy", "file-publishing", "image-publishing", "lookup")


APIGATEWAY_OPS = "ops.apigateway.amazonaws.com"


class DeployAccessStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        config: DeployConfig,
        qualifier: str,
        service_stack_name: str,
        function_name: str,
        create_oidc_provider: bool = True,
        **kwargs: Any,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        self.config = config
        self.qualifier = qualifier
        self.service_stack_name = service_stack_name
        self.function_name = function_name

        self.execution_policy = iam.ManagedPolicy(
            self,
            "ExecutionPolicy",
            managed_policy_name=EXECUTION_POLICY_NAME,
            description="What CloudFormation may do when deploying the a11y-audit service stack (ADR-0005)",
            statements=self._execution_statements(),
        )

        provider = self._oidc_provider(create_oidc_provider)
        self.github_role = iam.Role(
            self,
            "GitHubDeployRole",
            role_name=GITHUB_ROLE_NAME,
            description="GitHub Actions deploys a11y-audit from main (environment production only)",
            max_session_duration=Duration.hours(1),
            assumed_by=iam.WebIdentityPrincipal(  # pyright: ignore[reportArgumentType]
                provider.open_id_connect_provider_arn,
                conditions={
                    "StringEquals": {
                        f"{GITHUB_OIDC_HOST}:aud": "sts.amazonaws.com",
                        f"{GITHUB_OIDC_HOST}:sub": f"repo:{GITHUB_SUBJECT_REPOSITORY}:environment:{GITHUB_ENVIRONMENT}",
                    }
                },
            ),
        )
        for statement in self._github_statements():
            self.github_role.add_to_policy(statement)

        CfnOutput(self, "DeployRoleArn", value=self.github_role.role_arn)
        CfnOutput(self, "ExecutionPolicyArn", value=self.execution_policy.managed_policy_arn)

    def _oidc_provider(self, create: bool) -> iam.IOidcProvider:
        if create:
            return iam.OidcProviderNative(
                self,
                "GitHubOidc",
                url=f"https://{GITHUB_OIDC_HOST}",
                client_ids=["sts.amazonaws.com"],
            )
        # One provider per URL per account: reuse the one another project created. Its ARN is fixed.
        return iam.OidcProviderNative.from_oidc_provider_arn(
            self, "GitHubOidc", f"arn:aws:iam::{self.account}:oidc-provider/{GITHUB_OIDC_HOST}"
        )

    def _arn(self, service: str, resource: str, *, region: bool = True, account: bool = True) -> str:
        return f"arn:aws:{service}:{self.region if region else ''}:{self.account if account else ''}:{resource}"

    def _execution_statements(self) -> list[iam.PolicyStatement]:
        named = "a11y-audit*"
        zone = f"arn:aws:route53:::hostedzone/{self.config.hosted_zone_id}"
        repository = f"cdk-{self.qualifier}-container-assets-{self.account}-{self.region}"

        def allow(sid: str, actions: list[str], resources: list[str]) -> iam.PolicyStatement:
            return iam.PolicyStatement(sid=sid, actions=actions, resources=resources)

        return [
            allow("Lambda", ["lambda:*"], [self._arn("lambda", f"function:{named}")]),
            allow(
                "ImagePull",
                [
                    "ecr:BatchGetImage",
                    "ecr:GetDownloadUrlForLayer",
                    "ecr:GetRepositoryPolicy",
                    "ecr:SetRepositoryPolicy",
                ],
                [self._arn("ecr", f"repository/{repository}")],
            ),
            allow("Logs", ["logs:*"], [self._arn("logs", f"log-group:/aws/lambda/{named}")]),
            allow("LogsDescribe", ["logs:DescribeLogGroups"], ["*"]),
            allow("Roles", ["iam:*Role*"], [self._arn("iam", f"role/{self.service_stack_name}*", region=False)]),
            allow("Topic", ["sns:*"], [self._arn("sns", named)]),
            # Feature 004 (ADR-0008): the scan-limit table, by exact name, with the calls CloudFormation makes for it.
            allow(
                "ScanLimitTable",
                [
                    "dynamodb:CreateTable",
                    "dynamodb:DeleteTable",
                    "dynamodb:DescribeTable",
                    "dynamodb:UpdateTable",
                    "dynamodb:DescribeTimeToLive",
                    "dynamodb:UpdateTimeToLive",
                    "dynamodb:DescribeContinuousBackups",
                    "dynamodb:UpdateContinuousBackups",
                    "dynamodb:DescribeContributorInsights",
                    "dynamodb:DescribeKinesisStreamingDestination",
                    "dynamodb:GetResourcePolicy",
                    "dynamodb:TagResource",
                    "dynamodb:UntagResource",
                    "dynamodb:ListTagsOfResource",
                ],
                [self._arn("dynamodb", f"table/{SCAN_LIMIT_TABLE_NAME}")],
            ),
            allow(
                "Alarms",
                [
                    "cloudwatch:*Alarm*",
                    "cloudwatch:TagResource",
                    "cloudwatch:UntagResource",
                    "cloudwatch:ListTagsForResource",
                ],
                [self._arn("cloudwatch", f"alarm:{named}")],
            ),
            allow(
                "ApiGateway",
                # Tagging is checked as its own action, apart from the HTTP verbs (found on the first deploy).
                [
                    "apigateway:GET",
                    "apigateway:POST",
                    "apigateway:PUT",
                    "apigateway:PATCH",
                    "apigateway:DELETE",
                    "apigateway:TagResource",
                    "apigateway:UntagResource",
                ],
                [f"arn:aws:apigateway:{self.region}::/*"],
            ),
            # The first API Gateway custom domain in an account creates this service-linked role
            # (found on the first deploy). Only that one role, and only for API Gateway.
            iam.PolicyStatement(
                sid="ApiGatewayServiceRole",
                actions=["iam:CreateServiceLinkedRole"],
                resources=[
                    self._arn(
                        "iam", f"role/aws-service-role/{APIGATEWAY_OPS}/AWSServiceRoleForAPIGateway", region=False
                    )
                ],
                conditions={"StringEquals": {"iam:AWSServiceName": APIGATEWAY_OPS}},
            ),
            allow(
                "CertificateRequest",
                ["acm:RequestCertificate", "acm:DescribeCertificate", "acm:ListCertificates"],
                ["*"],
            ),
            allow(
                "Certificate",
                [
                    "acm:DeleteCertificate",
                    "acm:AddTagsToCertificate",
                    "acm:RemoveTagsFromCertificate",
                    "acm:ListTagsForCertificate",
                ],
                [self._arn("acm", "certificate/*")],
            ),
            allow(
                "DnsRecords",
                ["route53:ChangeResourceRecordSets", "route53:ListResourceRecordSets", "route53:GetHostedZone"],
                [zone],
            ),
            allow("DnsChange", ["route53:GetChange"], ["arn:aws:route53:::change/*"]),
            allow(
                "Budget",
                [
                    "budgets:ModifyBudget",
                    "budgets:ViewBudget",
                    "budgets:TagResource",
                    "budgets:UntagResource",
                    "budgets:ListTagsForResource",
                ],
                [self._arn("budgets", f"budget/{named}", region=False)],
            ),
            # CloudFormation resolves the template's bootstrap-version check with this role.
            allow(
                "BootstrapVersion",
                ["ssm:GetParameters"],
                [self._arn("ssm", f"parameter/cdk-bootstrap/{self.qualifier}/version")],
            ),
        ]

    def _github_statements(self) -> list[iam.PolicyStatement]:
        roles = [
            self._arn("iam", f"role/cdk-{self.qualifier}-{role}-role-{self.account}-{self.region}", region=False)
            for role in BOOTSTRAP_ROLES
        ]
        stacks = [
            self._arn("cloudformation", f"stack/{name}/*") for name in (self.service_stack_name, ACCESS_STACK_NAME)
        ]
        return [
            iam.PolicyStatement(sid="BootstrapRoles", actions=["sts:AssumeRole"], resources=roles),
            iam.PolicyStatement(
                sid="Rollback",
                actions=["lambda:GetAlias", "lambda:UpdateAlias"],
                # Lambda authorizes alias calls against the function's ARN, not the alias's (found on the first
                # GitHub deploy). The function has one alias, `live`.
                resources=[self._arn("lambda", f"function:{self.function_name}")],
            ),
            iam.PolicyStatement(sid="StackOutputs", actions=["cloudformation:DescribeStacks"], resources=stacks),
        ]
