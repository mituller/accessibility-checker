"""Builds the CDK app from a validated DeployConfig, so tests and `infra/app.py` share one code path."""

import aws_cdk as cdk

from a11y_infra.access_stack import ACCESS_STACK_NAME, DeployAccessStack
from a11y_infra.config import DeployConfig
from a11y_infra.limits import limits_for
from a11y_infra.service_stack import ALIAS_NAME, FUNCTION_NAME, SERVICE_STACK_NAME, ServiceStack

# Project-only CDK bootstrap (ADR-0005, research R7).
BOOTSTRAP_QUALIFIER = "a11yaudit"
TOOLKIT_STACK_NAME = "A11yAuditToolkit"
PROJECT_TAG_KEY = "project"
PROJECT_TAG_VALUE = "a11y-audit"


def synthesizer() -> cdk.DefaultStackSynthesizer:
    return cdk.DefaultStackSynthesizer(qualifier=BOOTSTRAP_QUALIFIER)


def build_app(config: DeployConfig, app: cdk.App | None = None, *, create_oidc_provider: bool = True) -> cdk.App:
    """Both stacks. `create_oidc_provider=False` reuses an existing GitHub OIDC provider in the account."""
    app = app or cdk.App()
    env = cdk.Environment(account=config.account, region=config.region)
    ServiceStack(
        app,
        SERVICE_STACK_NAME,
        config=config,
        limits=limits_for(config.service_online),
        env=env,
        synthesizer=synthesizer(),
        description="a11y-audit MCP server: Lambda, HTTP API, custom domain, alerts and budget (feature 002)",
    )
    DeployAccessStack(
        app,
        ACCESS_STACK_NAME,
        config=config,
        qualifier=BOOTSTRAP_QUALIFIER,
        service_stack_name=SERVICE_STACK_NAME,
        function_name=FUNCTION_NAME,
        alias_name=ALIAS_NAME,
        create_oidc_provider=create_oidc_provider,
        env=env,
        synthesizer=synthesizer(),
        description="a11y-audit deploy access: GitHub OIDC role and scoped CloudFormation policy (ADR-0005)",
    )
    cdk.Tags.of(app).add(PROJECT_TAG_KEY, PROJECT_TAG_VALUE)
    return app
