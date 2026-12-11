"""scripts/deploy.py state transitions with fakes (feature 002 P-01 to P-08; feature 004 P-09 to P-12, T056)."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

import pytest

import deploy

EMAIL = "alerts@example.com"
SHA = "a" * 40
ENV: dict[str, str] = {
    "A11Y_AWS_ACCOUNT": "111111111111",
    "A11Y_AWS_REGION": "us-east-1",
    "A11Y_DOMAIN_NAME": "example.com",
    "A11Y_HOSTED_ZONE_ID": "Z0000000000000",
    "A11Y_ALERT_EMAIL": EMAIL,
    "PATH": "/usr/bin",
}
URL = "https://a11y.example.com/mcp"
Command = tuple[list[str], dict[str, str], Path]


class NotFoundError(Exception):
    response: ClassVar[dict[str, dict[str, str]]] = {"Error": {"Code": "ResourceNotFoundException"}}


@dataclass
class FakeLambda:
    live: str | None = "7"
    updates: list[str] = field(default_factory=list[str])
    regions: list[str] = field(default_factory=list[str])

    def get_alias(self, *, FunctionName: str, Name: str) -> Mapping[str, Any]:
        assert (FunctionName, Name) == ("a11y-audit", "live")
        if self.live is None:
            raise NotFoundError
        return {"FunctionVersion": self.live}

    def update_alias(self, *, FunctionName: str, Name: str, FunctionVersion: str) -> Mapping[str, Any]:
        assert (FunctionName, Name) == ("a11y-audit", "live")
        self.updates.append(FunctionVersion)
        return {}


@dataclass
class World:
    cdk_exit: int = 0
    checks: list[bool] = field(default_factory=list[bool])
    lambda_: FakeLambda = field(default_factory=FakeLambda)
    environ: dict[str, str] = field(default_factory=lambda: dict(ENV))
    commands: list[Command] = field(default_factory=list[Command])
    checked: list[str] = field(default_factory=list[str])
    first_flags: list[bool] = field(default_factory=list[bool])
    lines: list[str] = field(default_factory=list[str])
    # Feature 004: the page check. Empty means every page check passes.
    page_checks: list[bool] = field(default_factory=list[bool])
    page_checked: list[str] = field(default_factory=list[str])
    events: list[str] = field(default_factory=list[str])
    previous_serves_page: bool = True

    def run(self, command: Sequence[str], env: Mapping[str, str], cwd: Path) -> int:
        self.commands.append((list(command), dict(env), cwd))
        return self.cdk_exit

    def check(self, url: str, first: bool) -> tuple[bool, str]:
        self.checked.append(url)
        self.first_flags.append(first)
        self.events.append("tool")
        passed = self.checks.pop(0)
        return passed, f"Check {'passed' if passed else 'failed'} at {url}."

    def check_previous(self, url: str) -> tuple[bool, str]:
        self.checked.append(url)
        self.first_flags.append(False)
        self.events.append("previous")
        passed = self.checks.pop(0)
        return passed, f"Check {'passed' if passed else 'failed'} at {url}."

    def page_check(self, url: str) -> tuple[bool, str]:
        self.page_checked.append(url)
        self.events.append("page")
        passed = self.page_checks.pop(0) if self.page_checks else True
        return passed, f"Page check {'passed' if passed else 'failed'} at {url}."

    def serves_page(self, url: str) -> bool:
        self.events.append("serves_page")
        return self.previous_serves_page

    def client(self, region: str) -> FakeLambda:
        self.lambda_.regions.append(region)
        return self.lambda_

    def main(self, *argv: str) -> int:
        deps = deploy.Deps(
            run=self.run,
            lambda_client=self.client,
            check=self.check,
            check_previous=self.check_previous,
            page_check=self.page_check,
            serves_page=self.serves_page,
            version=lambda: SHA,
            environ=self.environ,
            out=self.lines.append,
        )
        return deploy.main(list(argv), deps)

    @property
    def output(self) -> str:
        return "\n".join(self.lines)


@pytest.fixture
def world(capsys: pytest.CaptureFixture[str]) -> Any:
    created = World()
    yield created
    # P-08: the email is never printed, by the script or by anything it calls in-process.
    captured = capsys.readouterr()
    assert EMAIL not in created.output + captured.out + captured.err
    for command, _, _ in created.commands:
        assert EMAIL not in " ".join(command)


def test_p01_invalid_config(world: World) -> None:
    del world.environ["A11Y_DOMAIN_NAME"]
    world.environ["A11Y_ALERT_EMAIL"] = "not an email " + EMAIL
    assert world.main() == 4
    assert world.commands == [] and world.checked == [] and world.lambda_.regions == []
    assert "domainName is missing" in world.output
    assert "alertEmail is not valid" in world.output
    assert "Nothing was changed" in world.output


def test_p02_success(world: World) -> None:
    world.checks = [True]
    assert world.main() == 0
    [(command, env, cwd)] = world.commands
    assert command[:4] == ["npx", "cdk", "deploy", "A11yAuditService"]
    assert command[4:8] == ["--require-approval", "never", "--toolkit-stack-name", "A11yAuditToolkit"]
    contexts = {command[i + 1] for i, part in enumerate(command) if part == "--context"}
    assert f"version={SHA}" in contexts
    assert {"account=111111111111", "region=us-east-1", "domainName=example.com", "subdomain=a11y"} <= contexts
    assert {"hostedZoneId=Z0000000000000", "serviceOnline=true"} <= contexts
    assert not any(item.startswith("alertEmail=") for item in contexts)
    assert env["A11Y_ALERT_EMAIL"] == EMAIL  # through the environment, not the command line
    assert cwd == deploy.INFRA_DIR
    assert world.lambda_.regions == ["us-east-1"]
    assert world.checked == [URL]
    assert world.first_flags == [False]  # a later deployment: the short wait, so rollback stays quick
    assert world.lambda_.updates == []
    assert "Version live now: 7" in world.output
    assert f"version {SHA} is live" in world.output


def test_p03_check_fails_rolls_back(world: World) -> None:
    world.checks = [False, True]
    assert world.main() == 1
    assert world.lambda_.updates == ["7"]
    assert world.checked == [URL, URL]
    assert world.first_flags == [False, False]
    assert "Rolled back: version 7 is live again" in world.output


def test_p04_check_fails_on_first_deployment(world: World) -> None:
    world.lambda_.live = None
    world.checks = [False]
    assert world.main() == 2
    assert world.lambda_.updates == []
    assert world.first_flags == [True]  # a new domain: wait for its certificate
    assert "waiting up to 5 minutes" in world.output
    assert "first deployment" in world.output
    assert "no earlier version" in world.output


def test_p05_cdk_fails(world: World) -> None:
    world.cdk_exit = 1
    assert world.main() == 3
    assert world.checked == [] and world.lambda_.updates == []
    assert "previous version is still live" in world.output


def test_p06_offline_skips_check(world: World) -> None:
    assert world.main("--offline") == 0
    [(command, _, _)] = world.commands
    assert "serviceOnline=false" in command
    assert world.checked == []
    assert "offline" in world.output


def test_p06_online_overrides_environment(world: World) -> None:
    world.environ["A11Y_SERVICE_ONLINE"] = "false"
    world.checks = [True]
    assert world.main("--online") == 0
    assert "serviceOnline=true" in world.commands[0][0]
    assert world.checked == [URL]


def test_p07_rollback_check_also_fails(world: World) -> None:
    world.checks = [False, False]
    assert world.main() == 1
    assert world.lambda_.updates == ["7"]
    assert "previous version also failed the check" in world.output


def test_lambda_errors_other_than_not_found_propagate(world: World) -> None:
    def broken(*, FunctionName: str, Name: str) -> Mapping[str, Any]:
        raise PermissionError("denied")

    world.lambda_.get_alias = broken  # type: ignore[method-assign]
    with pytest.raises(PermissionError):
        world.main()
    assert world.commands == []


def test_git_version_dirty_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime

    answers = {"status": " M file.py", "rev-parse": SHA}
    monkeypatch.setattr(deploy, "_git", lambda *args: answers[args[0]])
    assert deploy.git_version(lambda: datetime(2026, 12, 9, 8, 30, 5, tzinfo=UTC)) == "local-20261209T083005Z"
    answers["status"] = ""
    assert deploy.git_version() == SHA


# --- --setup and --destroy (T041; research R7, R12) --------------------------------------------------------------

POLICY_ARN = "arn:aws:iam::111111111111:policy/A11yAuditCfnExecution"
ROLE_ARN = "arn:aws:iam::111111111111:role/A11yAuditGitHubDeploy"


class SetupWorld(World):
    """Also writes the access stack's outputs file when `cdk deploy --outputs-file` runs."""

    outputs: dict[str, str] | None = None

    def run(self, command: Sequence[str], env: Mapping[str, str], cwd: Path) -> int:
        code = super().run(command, env, cwd)
        if "--outputs-file" in command and code == 0 and self.outputs is not None:
            path = Path(command[command.index("--outputs-file") + 1])
            path.write_text(json.dumps({"A11yAuditDeployAccess": self.outputs}))
        return code


def test_setup_order_and_output() -> None:
    world = SetupWorld()
    world.outputs = {"ExecutionPolicyArn": POLICY_ARN, "DeployRoleArn": ROLE_ARN}
    assert world.main("--setup") == 0
    first, second, third = (command for command, _, _ in world.commands)
    assert first[:4] == ["npx", "cdk", "bootstrap", "aws://111111111111/us-east-1"]
    assert first[4:6] == ["--qualifier", "a11yaudit"]
    # Explicit, so a rerun doesn't keep the scoped policy, which can't update the access stack.
    assert (
        first[first.index("--cloudformation-execution-policies") + 1] == "arn:aws:iam::aws:policy/AdministratorAccess"
    )
    assert second[2:4] == ["deploy", "A11yAuditDeployAccess"]
    assert "githubOidcProvider=existing" not in second
    assert third[2:6] == ["bootstrap", "aws://111111111111/us-east-1", "--qualifier", "a11yaudit"]
    assert third[third.index("--cloudformation-execution-policies") + 1] == POLICY_ARN
    for command in (first, second, third):
        assert command[command.index("--toolkit-stack-name") + 1] == "A11yAuditToolkit"
    assert f"DEPLOY_ROLE_ARN={ROLE_ARN}" in world.output
    assert world.lambda_.regions == [] and world.checked == []
    assert EMAIL not in world.output


def test_setup_reuses_existing_oidc_provider() -> None:
    world = SetupWorld()
    world.outputs = {"ExecutionPolicyArn": POLICY_ARN, "DeployRoleArn": ROLE_ARN}
    assert world.main("--setup", "--existing-oidc-provider") == 0
    assert "githubOidcProvider=existing" in world.commands[1][0]


def test_setup_stops_when_a_step_fails() -> None:
    world = SetupWorld()
    world.cdk_exit = 1
    assert world.main("--setup") == 3
    assert len(world.commands) == 1
    assert "step 1" in world.output


def test_setup_without_outputs_fails() -> None:
    world = SetupWorld()
    assert world.main("--setup") == 3
    assert len(world.commands) == 2
    assert "did not report its outputs" in world.output


def test_existing_oidc_provider_needs_setup(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        World().main("--existing-oidc-provider")
    assert "only applies to --setup" in capsys.readouterr().err


def test_destroy(world: World) -> None:
    assert world.main("--destroy") == 0
    [(command, _, _)] = world.commands
    assert command[2:5] == ["destroy", "A11yAuditService", "--force"]
    assert "A11yAuditDeployAccess" not in command
    assert "resourcegroupstaggingapi" in world.output
    # The toolkit goes last: the access stack is deleted through its CloudFormation role.
    assert world.output.index("Delete the stack A11yAuditDeployAccess") < world.output.index(
        "Delete the stack A11yAuditToolkit last"
    )
    assert "hosted zone" in world.output
    assert world.lambda_.updates == [] and world.checked == []


def test_destroy_failure(world: World) -> None:
    world.cdk_exit = 1
    assert world.main("--destroy") == 3
    assert "Removal failed" in world.output


# --- Feature 004: the page check and the rollback check (research R10; T054, T056) -------------------------------


def test_p09_page_check_fails_rolls_back(world: World) -> None:
    world.checks = [True, True]
    world.page_checks = [False, True]
    assert world.main() == 1
    assert world.lambda_.updates == ["7"]
    assert world.events == ["tool", "page", "previous", "serves_page", "page"]
    assert world.page_checked == [URL, URL]
    assert "Page check failed" in world.output
    assert "Rolled back: version 7 is live again" in world.output


def test_p09_page_check_fails_again_after_rollback(world: World) -> None:
    world.checks = [True, True]
    world.page_checks = [False, False]
    assert world.main() == 1
    assert "previous version also failed the check" in world.output


def test_p10_both_pass(world: World) -> None:
    world.checks = [True]
    assert world.main() == 0
    assert world.events == ["tool", "page"]
    assert world.lambda_.updates == []


def test_p10_page_check_waits_for_the_tool_check(world: World) -> None:
    world.checks = [False, True]
    assert world.main() == 1
    # The new version's page is never checked when its tool check fails.
    assert world.events[:2] == ["tool", "previous"]


def test_p10_first_deployment_runs_the_page_check(world: World) -> None:
    world.lambda_.live = None
    world.checks = [True]
    world.page_checks = [False]
    assert world.main() == 2
    assert world.events == ["tool", "page"]
    assert "no earlier version" in world.output


def test_p11_rollback_to_a_version_without_the_scan_page(world: World) -> None:
    world.checks = [True, True]
    world.page_checks = [False]
    world.previous_serves_page = False
    assert world.main() == 1
    assert world.events == ["tool", "page", "previous", "serves_page"]
    assert "doesn't serve the scan page" in world.output
    assert "Rolled back: version 7 is live again" in world.output


def test_p12_rollback_check_needs_only_get_criterion(monkeypatch: pytest.MonkeyPatch) -> None:
    import remote_check

    calls: list[dict[str, Any]] = []

    def fake_check(url: str, **kwargs: Any) -> tuple[bool, str]:
        calls.append({"url": url, **kwargs})
        return True, "ok"

    monkeypatch.setattr(remote_check, "check", fake_check)
    deploy._check_previous(URL)  # pyright: ignore[reportPrivateUsage]
    deploy._check(URL, False)  # pyright: ignore[reportPrivateUsage]
    assert calls == [{"url": URL, "tools": ("get_criterion",)}, {"url": URL}]
