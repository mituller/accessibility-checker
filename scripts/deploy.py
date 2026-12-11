"""Deploy the a11y-audit service and check it (contracts/deployment-config.md; data-model.md `Deployment`).

Steps: validate the inputs, note the version `live` points to, run `cdk deploy`, then check the public address.
If the check fails, point `live` back to the previous version and check again.

Usage: uv run --group infra scripts/deploy.py [--offline | --online]
       uv run --group infra scripts/deploy.py --setup [--existing-oidc-provider]   (once, as an administrator)
       uv run --group infra scripts/deploy.py --destroy
Inputs come from `A11Y_*` environment variables (contracts/deployment-config.md). The alert email is never printed.

Exit status: 0 deployed and checked (or taken offline, set up, removed), 1 check failed and rolled back, 2 check
failed with nothing to roll back to, 3 infrastructure deployment failed, 4 inputs not valid.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, cast

REPO_ROOT = Path(__file__).resolve().parent.parent
INFRA_DIR = REPO_ROOT / "infra"
sys.path.insert(0, str(INFRA_DIR))

from a11y_infra.access_stack import ACCESS_STACK_NAME  # noqa: E402
from a11y_infra.app_builder import BOOTSTRAP_QUALIFIER, TOOLKIT_STACK_NAME  # noqa: E402
from a11y_infra.config import ConfigError, DeployConfig  # noqa: E402
from a11y_infra.service_stack import ALIAS_NAME, FUNCTION_NAME  # noqa: E402

SERVICE_STACK = "A11yAuditService"

EXIT_OK = 0
EXIT_ROLLED_BACK = 1
EXIT_NO_PREVIOUS = 2
EXIT_CDK_FAILED = 3
EXIT_INVALID_CONFIG = 4

# Context keys passed on the command line. The alert email goes through the environment instead, so it never
# appears in a command line, a process listing or this script's output.
_SECRET_CONTEXT = {"alertEmail": "A11Y_ALERT_EMAIL"}


class LambdaApi(Protocol):
    """The two Lambda calls the script makes (boto3's `lambda` client satisfies this)."""

    def get_alias(self, *, FunctionName: str, Name: str) -> Mapping[str, Any]: ...

    def update_alias(self, *, FunctionName: str, Name: str, FunctionVersion: str) -> Mapping[str, Any]: ...


Runner = Callable[[Sequence[str], Mapping[str, str], Path], int]
Checker = Callable[[str, bool], tuple[bool, str]]  # (url, first deployment)
PreviousChecker = Callable[[str], tuple[bool, str]]  # (url) after a rollback
PageChecker = Callable[[str], tuple[bool, str]]  # (url) -> (passed, message); feature 004


def _run(command: Sequence[str], env: Mapping[str, str], cwd: Path) -> int:
    return subprocess.run(list(command), env=dict(env), cwd=cwd, check=False).returncode


def _lambda_client(region: str) -> LambdaApi:
    import boto3  # pyright: ignore[reportMissingTypeStubs]

    return cast(LambdaApi, boto3.client("lambda", region_name=region))  # pyright: ignore[reportUnknownMemberType]


# A new custom domain takes a few minutes to serve its certificate, so the first deployment waits up to 5 minutes.
# Later deployments keep the short wait (enough for a cold start), so a bad version is rolled back quickly.
FIRST_CHECK_RETRIES = 30
FIRST_CHECK_DELAY = 10


def _check(url: str, first: bool) -> tuple[bool, str]:
    import remote_check

    if first:
        return remote_check.check(url, retries=FIRST_CHECK_RETRIES, delay=FIRST_CHECK_DELAY)
    return remote_check.check(url)


def _check_previous(url: str) -> tuple[bool, str]:
    # The version rolled back to may be older than feature 004, so only get_criterion is required of it.
    import remote_check

    return remote_check.check(url, tools=("get_criterion",))


def _page_check(url: str) -> tuple[bool, str]:
    import remote_check

    return remote_check.page_check(url)


def _serves_page(url: str) -> bool:
    import remote_check

    return remote_check.serves_page(url)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip()


def git_version(now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> str:
    """The commit SHA, or `local-<timestamp>` when the working tree has uncommitted changes."""
    if _git("status", "--porcelain"):
        return f"local-{now().strftime('%Y%m%dT%H%M%SZ')}"
    return _git("rev-parse", "HEAD")


@dataclass
class Deps:
    """What the script talks to. Tests replace these with fakes."""

    run: Runner = _run
    lambda_client: Callable[[str], LambdaApi] = _lambda_client
    check: Checker = _check
    check_previous: PreviousChecker = _check_previous
    page_check: PageChecker = _page_check
    serves_page: Callable[[str], bool] = _serves_page
    version: Callable[[], str] = git_version
    environ: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))
    out: Callable[[str], None] = print


def is_not_found(exc: Exception) -> bool:
    code = getattr(exc, "response", {}).get("Error", {}).get("Code")
    return code == "ResourceNotFoundException" or type(exc).__name__ == "ResourceNotFoundException"


def live_version(client: LambdaApi) -> str | None:
    """The version `live` points to now, or None before the first deployment."""
    try:
        return str(client.get_alias(FunctionName=FUNCTION_NAME, Name=ALIAS_NAME)["FunctionVersion"])
    except Exception as exc:
        if is_not_found(exc):
            return None
        raise


def cdk_command(config: DeployConfig, *args: str, extra_context: Mapping[str, str] | None = None) -> list[str]:
    """`npx cdk <args>` with the project's toolkit stack and every non-secret input as context."""
    command = ["npx", "cdk", *args, "--toolkit-stack-name", TOOLKIT_STACK_NAME]
    for key, value in {**config.context(), **(extra_context or {})}.items():
        if key not in _SECRET_CONTEXT:
            command += ["--context", f"{key}={value}"]
    return command


def cdk_deploy_command(config: DeployConfig) -> list[str]:
    return cdk_command(config, "deploy", SERVICE_STACK, "--require-approval", "never")


# Setup step 1 names this explicitly: `cdk bootstrap` without a policy keeps the previous one, and the scoped policy
# can't update the access stack that defines it (it may not change IAM policies).
ADMIN_POLICY_ARN = "arn:aws:iam::aws:policy/AdministratorAccess"


def bootstrap_command(config: DeployConfig, execution_policy_arn: str) -> list[str]:
    args = ["bootstrap", f"aws://{config.account}/{config.region}", "--qualifier", BOOTSTRAP_QUALIFIER]
    args += ["--cloudformation-execution-policies", execution_policy_arn]
    return cdk_command(config, *args)


def cdk_environment(config: DeployConfig, environ: Mapping[str, str]) -> dict[str, str]:
    env = dict(environ)
    context = config.context()
    for key, variable in _SECRET_CONTEXT.items():
        env[variable] = context[key]
    return env


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="deploy", description=__doc__.splitlines()[0] if __doc__ else None)
    state = parser.add_mutually_exclusive_group()
    state.add_argument("--offline", action="store_true", help="deploy with the service taken offline (no traffic)")
    state.add_argument("--online", action="store_true", help="deploy with the service online")
    state.add_argument("--setup", action="store_true", help="one-time setup: bootstrap and deploy access (admin)")
    state.add_argument("--destroy", action="store_true", help="remove the service stack, then list cleanup steps")
    parser.add_argument(
        "--existing-oidc-provider",
        action="store_true",
        help="with --setup: reuse the account's GitHub OIDC provider instead of creating one",
    )
    args = parser.parse_args(argv)
    if args.existing_oidc_provider and not args.setup:
        parser.error("--existing-oidc-provider only applies to --setup")
    return args


def load_config(args: argparse.Namespace, deps: Deps) -> DeployConfig | None:
    context: dict[str, object] = {"version": deps.version()}
    if args.offline or args.online:
        context["serviceOnline"] = "true" if args.online else "false"
    try:
        return DeployConfig.from_sources(context, deps.environ)
    except ConfigError as exc:
        deps.out(str(exc))
        deps.out("Nothing was changed.")
        return None


def deploy(config: DeployConfig, deps: Deps) -> int:
    out = deps.out
    state = "online" if config.service_online else "offline"
    out(f"Deploying version {config.version} to {config.public_host}, service {state}.")
    client = deps.lambda_client(config.region)
    previous = live_version(client)
    out(f"Version live now: {previous}." if previous else "No version is live yet: this is the first deployment.")

    if deps.run(cdk_deploy_command(config), cdk_environment(config, deps.environ), INFRA_DIR) != 0:
        out("Deployment failed: the infrastructure update did not complete. CloudFormation rolled it back.")
        out("The previous version is still live." if previous else "Nothing was live before.")
        return EXIT_CDK_FAILED

    if not config.service_online:
        out("Deployment succeeded: the service is offline and refuses all requests. No check was run.")
        return EXIT_OK

    if previous is None:
        out("First deployment: waiting up to 5 minutes for the new address to start serving its certificate.")
    passed, message = deps.check(config.public_url, previous is None)
    out(message)
    if passed:
        # Feature 004 (research R10): the page is part of the release. Check it only once the tool check passes.
        passed, message = deps.page_check(config.public_url)
        out(message)
    if passed:
        out(f"Deployment succeeded: version {config.version} is live at {config.public_url}.")
        return EXIT_OK

    if previous is None:
        out("Deployment failed: the check failed and there is no earlier version to go back to.")
        out("The service is not working. Fix the problem and deploy again, or run with --offline.")
        return EXIT_NO_PREVIOUS

    out(f"Rolling back: pointing {ALIAS_NAME} to version {previous}.")
    client.update_alias(FunctionName=FUNCTION_NAME, Name=ALIAS_NAME, FunctionVersion=previous)
    passed_again, message_again = deps.check_previous(config.public_url)
    out(message_again)
    if passed_again and deps.serves_page(config.public_url):
        passed_again, message_again = deps.page_check(config.public_url)
        out(message_again)
    elif passed_again:
        out(f"Version {previous} doesn't serve the scan page (it is older than the page), so only the tool check ran.")
    if passed_again:
        out(f"Rolled back: version {previous} is live again and passes the check. The new version failed it.")
    else:
        out(f"Rolled back to version {previous}, but the previous version also failed the check.")
    return EXIT_ROLLED_BACK


def setup(config: DeployConfig, deps: Deps, *, existing_oidc_provider: bool) -> int:
    """Research R7 setup order: bootstrap, deploy the access stack, bootstrap again with the scoped policy."""
    out = deps.out
    env = cdk_environment(config, deps.environ)
    out(f"Step 1 of 3: bootstrapping CDK for this project only (qualifier {BOOTSTRAP_QUALIFIER}).")
    out("CloudFormation uses administrator access until step 3 switches it to the scoped policy.")
    if deps.run(bootstrap_command(config, ADMIN_POLICY_ARN), env, INFRA_DIR) != 0:
        out("Setup failed at step 1: the bootstrap did not complete.")
        return EXIT_CDK_FAILED

    out(f"Step 2 of 3: deploying {ACCESS_STACK_NAME} (GitHub role and execution policy).")
    extra = {"githubOidcProvider": "existing"} if existing_oidc_provider else None
    with tempfile.TemporaryDirectory() as scratch:
        outputs_file = Path(scratch) / "outputs.json"
        command = cdk_command(
            config,
            "deploy",
            ACCESS_STACK_NAME,
            "--require-approval",
            "never",
            "--outputs-file",
            str(outputs_file),
            extra_context=extra,
        )
        if deps.run(command, env, INFRA_DIR) != 0:
            out(f"Setup failed at step 2: {ACCESS_STACK_NAME} did not deploy.")
            if not existing_oidc_provider:
                out(
                    "If GitHub's OIDC provider already exists in this account, run again with --existing-oidc-provider."
                )
            return EXIT_CDK_FAILED
        outputs: dict[str, str] = (
            json.loads(outputs_file.read_text()).get(ACCESS_STACK_NAME, {}) if outputs_file.exists() else {}
        )
    policy_arn, role_arn = outputs.get("ExecutionPolicyArn"), outputs.get("DeployRoleArn")
    if not policy_arn or not role_arn:
        out(f"Setup failed at step 2: {ACCESS_STACK_NAME} did not report its outputs.")
        return EXIT_CDK_FAILED

    out("Step 3 of 3: bootstrapping again, so CloudFormation uses the scoped policy instead of administrator access.")
    if deps.run(bootstrap_command(config, policy_arn), env, INFRA_DIR) != 0:
        out("Setup failed at step 3: the bootstrap with the scoped policy did not complete.")
        return EXIT_CDK_FAILED

    out("Setup complete. Set this variable in the GitHub environment `production`:")
    out(f"DEPLOY_ROLE_ARN={role_arn}")
    return EXIT_OK


CLEANUP_STEPS = (
    "Remaining cleanup, in this order (docs/deploy.md, Removing everything):",
    "1. Bootstrap again with AdministratorAccess, so CloudFormation can delete the access stack's IAM resources.",
    f"2. Delete the stack {ACCESS_STACK_NAME}.",
    f"3. Empty and delete the image repository cdk-{BOOTSTRAP_QUALIFIER}-container-assets-<account>-<region>.",
    f"4. Empty and delete the bootstrap bucket cdk-{BOOTSTRAP_QUALIFIER}-assets-<account>-<region>.",
    f"5. Delete the stack {TOOLKIT_STACK_NAME} last: the other stacks are deleted through its role.",
    "6. Confirm nothing is left:",
    "   aws resourcegroupstaggingapi get-resources --tag-filters Key=project,Values=a11y-audit",
    "The hosted zone and its other records were not touched.",
)


def destroy(config: DeployConfig, deps: Deps) -> int:
    out = deps.out
    out(f"Removing {SERVICE_STACK}: the function, API, address, certificate, alarms, topic and budget.")
    if (
        deps.run(
            cdk_command(config, "destroy", SERVICE_STACK, "--force"), cdk_environment(config, deps.environ), INFRA_DIR
        )
        != 0
    ):
        out(f"Removal failed: {SERVICE_STACK} was not deleted. See the CloudFormation console for the reason.")
        return EXIT_CDK_FAILED
    out(f"{SERVICE_STACK} is removed. Earlier function versions were kept for rollback and are deleted with it.")
    for line in CLEANUP_STEPS:
        out(line)
    return EXIT_OK


def main(argv: Sequence[str] | None = None, deps: Deps | None = None) -> int:
    args = parse_args(argv)
    deps = deps or Deps()
    config = load_config(args, deps)
    if config is None:
        return EXIT_INVALID_CONFIG
    if args.setup:
        return setup(config, deps, existing_oidc_provider=args.existing_oidc_provider)
    if args.destroy:
        return destroy(config, deps)
    return deploy(config, deps)


if __name__ == "__main__":
    sys.exit(main())
