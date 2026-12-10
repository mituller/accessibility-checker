"""Deployment inputs (data-model.md `DeployConfig`; contracts/deployment-config.md).

Values come from CDK context (`-c key=value`) or `A11Y_*` environment variables; context wins. Nothing here is
stored in the repository. Error messages name the field and the expected form, and never include the alert email.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

DEFAULT_SUBDOMAIN = "a11y"


class ConfigError(ValueError):
    """One or more deployment inputs are missing or malformed."""


@dataclass(frozen=True)
class _Input:
    key: str  # CDK context key
    env: str  # environment variable
    pattern: str
    expected: str  # human-readable form, used in errors
    required: bool = True
    secret: bool = False


_INPUTS: tuple[_Input, ...] = (
    _Input("account", "A11Y_AWS_ACCOUNT", r"\d{12}", "12 digits"),
    _Input("region", "A11Y_AWS_REGION", r"[a-z]{2}(-[a-z]+)+-\d", "an AWS region code such as us-east-1"),
    _Input(
        "domainName",
        "A11Y_DOMAIN_NAME",
        r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",
        "a lower-case domain name with at least one dot and no trailing dot, such as example.com",
    ),
    _Input(
        "subdomain",
        "A11Y_SUBDOMAIN",
        r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?",
        "one lower-case DNS label, such as a11y",
        required=False,
    ),
    _Input("hostedZoneId", "A11Y_HOSTED_ZONE_ID", r"Z[A-Z0-9]{1,31}", "a Route 53 hosted zone ID starting with Z"),
    _Input("alertEmail", "A11Y_ALERT_EMAIL", r"[^@\s]+@[^@\s]+", "an email address", secret=True),
    _Input(
        "serviceOnline",
        "A11Y_SERVICE_ONLINE",
        r"(?i:true|false)",
        "true or false",
        required=False,
    ),
    _Input(
        "version",
        "A11Y_VERSION",
        r"[0-9a-f]{40}|local-\d{8}T\d{6}Z",
        "a 40-character lower-case commit SHA, or local-YYYYMMDDTHHMMSSZ",
    ),
)


@dataclass(frozen=True, slots=True)
class DeployConfig:
    account: str
    region: str
    domain_name: str
    hosted_zone_id: str
    alert_email: str = field(repr=False)
    version: str
    subdomain: str = DEFAULT_SUBDOMAIN
    service_online: bool = True

    @property
    def public_host(self) -> str:
        return f"{self.subdomain}.{self.domain_name}"

    @property
    def public_url(self) -> str:
        return f"https://{self.public_host}/mcp"

    def context(self) -> dict[str, str]:
        """The values as CDK context, for `cdk deploy -c key=value`."""
        return {
            "account": self.account,
            "region": self.region,
            "domainName": self.domain_name,
            "subdomain": self.subdomain,
            "hostedZoneId": self.hosted_zone_id,
            "alertEmail": self.alert_email,
            "serviceOnline": "true" if self.service_online else "false",
            "version": self.version,
        }

    @classmethod
    def from_sources(cls, context: Mapping[str, object], environ: Mapping[str, str]) -> "DeployConfig":
        values: dict[str, str] = {}
        errors: list[str] = []
        for spec in _INPUTS:
            raw = context.get(spec.key)
            if raw is None or raw == "":
                raw = environ.get(spec.env)
            if raw is None or raw == "":
                if spec.required:
                    errors.append(f"{spec.key} is missing: set context `{spec.key}` or `{spec.env}` ({spec.expected})")
                continue
            text = str(raw).strip()
            if not re.fullmatch(spec.pattern, text):
                shown = "" if spec.secret else f" (got {text!r})"
                errors.append(f"{spec.key} is not valid{shown}: expected {spec.expected}")
                continue
            values[spec.key] = text
        if errors:
            raise ConfigError("Deployment inputs are not valid:\n- " + "\n- ".join(errors))
        return cls(
            account=values["account"],
            region=values["region"],
            domain_name=values["domainName"],
            hosted_zone_id=values["hostedZoneId"],
            alert_email=values["alertEmail"],
            version=values["version"],
            subdomain=values.get("subdomain", DEFAULT_SUBDOMAIN),
            service_online=values.get("serviceOnline", "true").lower() == "true",
        )
