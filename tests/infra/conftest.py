"""Synthesize the CDK app once per configuration, with the plan's placeholder values (no AWS access)."""

from typing import Any

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Template

from cdk_support import placeholder_config, stack, synth


@pytest.fixture(scope="session")
def online_app() -> cdk.App:
    return synth(placeholder_config())


@pytest.fixture(scope="session")
def offline_app() -> cdk.App:
    return synth(placeholder_config(serviceOnline="false"))


@pytest.fixture(scope="session")
def service(online_app: cdk.App) -> Template:
    return Template.from_stack(stack(online_app, "A11yAuditService"))


@pytest.fixture(scope="session")
def service_offline(offline_app: cdk.App) -> Template:
    return Template.from_stack(stack(offline_app, "A11yAuditService"))


@pytest.fixture(scope="session")
def access(online_app: cdk.App) -> Template:
    return Template.from_stack(stack(online_app, "A11yAuditDeployAccess"))


@pytest.fixture(scope="session")
def service_json(service: Template) -> dict[str, Any]:
    return dict(service.to_json())
