"""Shared helpers for the infrastructure tests: synthesize with the plan's placeholder values (no AWS access)."""

import aws_cdk as cdk

from a11y_infra.app_builder import build_app
from a11y_infra.config import DeployConfig

PLACEHOLDER: dict[str, str] = {
    "account": "111111111111",
    "region": "us-east-1",
    "domainName": "example.com",
    "hostedZoneId": "Z0000000000000",
    "alertEmail": "alerts@example.com",
    "version": "0" * 40,
}


def placeholder_config(**overrides: str) -> DeployConfig:
    return DeployConfig.from_sources({**PLACEHOLDER, **overrides}, {})


def synth(config: DeployConfig) -> cdk.App:
    return build_app(config)


def stack(app: cdk.App, name: str) -> cdk.Stack:
    found = app.node.try_find_child(name)
    assert isinstance(found, cdk.Stack), f"stack {name} not found"
    return found
