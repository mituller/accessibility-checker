"""CDK app entry point (`cdk synth` / `cdk deploy` run this through infra/cdk.json)."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from a11y_infra.app_builder import build_app
from a11y_infra.config import ConfigError, DeployConfig


def main() -> None:
    import aws_cdk as cdk

    probe = cdk.App()
    keys = ("account", "region", "domainName", "subdomain", "hostedZoneId", "alertEmail", "serviceOnline", "version")
    context = {key: probe.node.try_get_context(key) for key in keys}
    try:
        config = DeployConfig.from_sources(context, os.environ)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(4) from exc
    # Set `-c githubOidcProvider=existing` when the account already has GitHub's OIDC provider (docs/deploy.md).
    create_oidc_provider = probe.node.try_get_context("githubOidcProvider") != "existing"
    build_app(config, app=probe, create_oidc_provider=create_oidc_provider).synth()


if __name__ == "__main__":
    main()
