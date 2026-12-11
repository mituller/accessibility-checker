"""S-01 to S-04: server start (plan.md Test Plan)."""

import hashlib
import time
from pathlib import Path

import pytest
from fastmcp import Client

from a11y_audit.domain.wcag_data import load_wcag
from a11y_audit.server.app import create_app, main, parse_args
from helpers import copy_data, tamper


def test_s02_hash_mismatch_exits_non_zero_naming_both_hashes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data_dir = copy_data(tmp_path)
    tamper(data_dir)
    expected = load_wcag()[0].sha256
    actual = hashlib.sha256((data_dir / "wcag.json").read_bytes()).hexdigest()
    with pytest.raises(SystemExit) as excinfo:
        main([], data_path=data_dir)
    assert excinfo.value.code not in (0, None)
    err = capsys.readouterr().err
    assert expected in err
    assert actual in err


@pytest.mark.parametrize(
    "argv, transport", [([], "stdio"), (["--transport", "stdio"], "stdio"), (["--transport", "http"], "http")]
)
def test_s03_transport_option(argv: list[str], transport: str) -> None:
    assert parse_args(argv).transport == transport


def test_s03_unknown_transport_exits_with_usage(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        parse_args(["--transport", "carrier-pigeon"])
    assert excinfo.value.code == 2
    assert "usage" in capsys.readouterr().err.lower()


def test_s04_load_time() -> None:
    start = time.perf_counter()
    load_wcag()
    assert time.perf_counter() - start < 1.0


@pytest.mark.anyio
async def test_s01_registers_exactly_the_two_tools() -> None:
    async with Client(create_app()) as client:
        assert [tool.name for tool in await client.list_tools()] == ["get_criterion", "scan_page"]


def test_allow_loopback_scans_refused_on_lambda(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """T032: the development-only flag can't be used where Lambda runs the server."""
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "a11y-audit")
    with pytest.raises(SystemExit) as excinfo:
        main(["--allow-loopback-scans", "--transport", "http"])
    assert excinfo.value.code == 2
    assert "--allow-loopback-scans" in capsys.readouterr().err


def test_allow_loopback_scans_option() -> None:
    assert parse_args(["--allow-loopback-scans"]).allow_loopback_scans
    assert not parse_args([]).allow_loopback_scans


@pytest.mark.anyio
async def test_s01_instructions_reach_the_client() -> None:
    async with Client(create_app()) as client:
        instructions = client.instructions
        assert instructions is not None
        assert "Look up a success criterion by number, such as 1.4.3, or by name" in instructions


def test_self_test_option() -> None:
    assert parse_args(["--self-test"]).self_test
    assert not parse_args([]).self_test


def test_self_test_fails_when_the_known_failure_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """T021: exit 1 unless axe finds the self-test page's known failure."""
    from a11y_audit.server import app as app_module

    monkeypatch.setattr(app_module, "SELF_TEST_RULE", "no-such-rule")
    with pytest.raises(SystemExit) as excinfo:
        main(["--self-test"])
    assert excinfo.value.code == 1


@pytest.mark.scan
def test_self_test_passes_with_the_real_browser() -> None:
    """T021: the container runs this; it scans an inline page with no network."""
    with pytest.raises(SystemExit) as excinfo:
        main(["--self-test"])
    assert excinfo.value.code == 0
