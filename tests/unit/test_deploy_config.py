"""DeployConfig: deployment inputs from CDK context or environment (plan Test Plan G-01 to G-08)."""

import pytest

from a11y_infra.config import ConfigError, DeployConfig

EMAIL = "alerts@example.com"
SHA = "0" * 40

VALID_CONTEXT: dict[str, str] = {
    "account": "111111111111",
    "region": "us-east-1",
    "domainName": "example.com",
    "hostedZoneId": "Z0000000000000",
    "alertEmail": EMAIL,
    "version": SHA,
}

ENV_NAMES = {
    "account": "A11Y_AWS_ACCOUNT",
    "region": "A11Y_AWS_REGION",
    "domainName": "A11Y_DOMAIN_NAME",
    "hostedZoneId": "A11Y_HOSTED_ZONE_ID",
    "alertEmail": "A11Y_ALERT_EMAIL",
    "version": "A11Y_VERSION",
}


def build(**overrides: str | None) -> DeployConfig:
    context: dict[str, str | None] = {**VALID_CONTEXT, **overrides}
    return DeployConfig.from_sources(context, {})


def test_g01_valid_input() -> None:
    config = build()
    assert config.account == "111111111111"
    assert config.region == "us-east-1"
    assert config.domain_name == "example.com"
    assert config.hosted_zone_id == "Z0000000000000"
    assert config.alert_email == EMAIL
    assert config.version == SHA
    assert config.public_host == "a11y.example.com"
    assert config.public_url == "https://a11y.example.com/mcp"


@pytest.mark.parametrize("key", sorted(VALID_CONTEXT))
def test_g02_missing_required_field(key: str) -> None:
    with pytest.raises(ConfigError) as excinfo:
        build(**{key: None})
    message = str(excinfo.value)
    assert key in message
    assert ENV_NAMES[key] in message


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("account", "11111111111"),
        ("account", "11111111111a"),
        ("region", "US-East"),
        ("region", "useast1"),
        ("domainName", "example.com."),
        ("domainName", "localhost"),
        ("domainName", "Example.com"),
        ("hostedZoneId", "0000000000000"),
        ("subdomain", "a.b"),
        ("subdomain", "-mcp"),
        ("alertEmail", "alerts.example.com"),
        ("alertEmail", "a@b@c"),
        ("serviceOnline", "yes"),
        ("version", "abc123"),
    ],
)
def test_g03_malformed_field(key: str, value: str) -> None:
    with pytest.raises(ConfigError) as excinfo:
        build(**{key: value})
    assert key in str(excinfo.value)


def test_g04_email_never_echoed() -> None:
    bad = "not-an-email-secret-value"
    with pytest.raises(ConfigError) as excinfo:
        build(alertEmail=bad)
    assert bad not in str(excinfo.value)
    with pytest.raises(ConfigError) as excinfo:
        build(account="x", alertEmail=EMAIL)
    assert EMAIL not in str(excinfo.value)
    config = build()
    assert EMAIL not in repr(config)
    assert EMAIL not in str(config)


@pytest.mark.parametrize(("value", "expected"), [("true", True), ("FALSE", False), ("True", True), ("false", False)])
def test_g05_service_online_parsed(value: str, expected: bool) -> None:
    assert build(serviceOnline=value).service_online is expected


def test_g05_service_online_default() -> None:
    assert build().service_online is True


def test_g06_subdomain_default_and_override() -> None:
    assert build().subdomain == "a11y"
    config = build(subdomain="a11y")
    assert config.public_host == "a11y.example.com"


def test_g07_context_wins_over_environment() -> None:
    environ = {"A11Y_AWS_REGION": "eu-west-1", "A11Y_SUBDOMAIN": "env-sub"}
    config = DeployConfig.from_sources(VALID_CONTEXT, environ)
    assert config.region == "us-east-1"
    assert config.subdomain == "env-sub"


def test_g07_environment_alone() -> None:
    environ = {ENV_NAMES[key]: value for key, value in VALID_CONTEXT.items()}
    config = DeployConfig.from_sources({}, environ)
    assert config.public_url == "https://a11y.example.com/mcp"


@pytest.mark.parametrize("value", [SHA, "a" * 40, "local-20261209T101500Z"])
def test_g08_version_accepted(value: str) -> None:
    assert build(version=value).version == value


@pytest.mark.parametrize("value", ["A" * 40, "a" * 39, "local-today", "local-20261209"])
def test_g08_version_rejected(value: str) -> None:
    with pytest.raises(ConfigError):
        build(version=value)


def test_all_errors_reported_together() -> None:
    with pytest.raises(ConfigError) as excinfo:
        build(account="x", region="y")
    message = str(excinfo.value)
    assert "account" in message
    assert "region" in message
