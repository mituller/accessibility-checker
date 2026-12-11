"""remote_check.py and burst_check.py (plan Test Plan Q-01 to Q-04, B-01 to B-03)."""

import asyncio
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

import httpx2
import pytest

import burst_check
import remote_check
from http_server import free_port, running_server


@pytest.fixture(scope="module")
def mcp_url() -> Iterator[str]:
    with running_server() as url:
        yield f"{url}/mcp"


# --- remote_check (US1) ------------------------------------------------------------------------------------------


def test_q01_live_local_server(mcp_url: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert remote_check.main(["--url", mcp_url, "--retries", "1"]) == 0
    assert "found 1.4.3" in capsys.readouterr().out


def test_q02_unreachable_server() -> None:
    sleeps: list[float] = []
    url = f"http://127.0.0.1:{free_port()}/mcp"
    passed, message = remote_check.check(url, retries=2, delay=0.25, timeout=2, sleep=sleeps.append)
    assert not passed
    assert "could not reach the server" in message
    assert "2 attempts" in message
    assert sleeps == [0.25]


def test_q03_wrong_answer(mcp_url: str) -> None:
    passed, message = remote_check.check(mcp_url, query="9.9.9", retries=1)
    assert not passed
    assert "not_found" in message


def test_q03_error_answer(mcp_url: str) -> None:
    passed, message = remote_check.check(mcp_url, query="   ", retries=1)
    assert not passed
    assert "error" in message


def test_q04_full_comparison(mcp_url: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    assert asyncio.run(remote_check.compare_full(mcp_url, pace=0)) == []
    monkeypatch.setattr(remote_check, "FULL_PACE_SECONDS", 0)
    assert remote_check.main(["--url", mcp_url, "--retries", "1", "--full"]) == 0
    assert "all 10 scenarios match" in capsys.readouterr().out


def test_q05_both_tools_listed(mcp_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # T053: the default check requires get_criterion and scan_page in the listing.
    assert remote_check.EXPECTED_TOOLS == ("get_criterion", "scan_page")
    assert asyncio.run(remote_check.check_once(mcp_url)) is None
    monkeypatch.setattr(remote_check, "EXPECTED_TOOLS", ("get_criterion", "scan_page", "scan_site"))
    failure = asyncio.run(remote_check.check_once(mcp_url))
    assert failure is not None
    assert "doesn't list scan_site" in failure


def test_q05_full_comparison_covers_scan_page(mcp_url: str) -> None:
    # The --full comparison covers scan_page's description and schemas: a local app whose scan_page description
    # differs is reported.
    from a11y_audit.server.app import create_app

    local = create_app()

    async def differences() -> list[str]:
        tool = await local.get_tool("scan_page")
        assert tool is not None
        tool.description = "changed"
        return await remote_check.compare_full(mcp_url, pace=0, local=local)

    assert asyncio.run(differences()) == ["tool scan_page: description or schemas differ"]


def test_q05_tools_can_be_relaxed_for_a_rollback(mcp_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(remote_check, "EXPECTED_TOOLS", ("get_criterion", "scan_site"))
    passed, _ = remote_check.check(mcp_url, retries=1)
    assert not passed
    passed, _ = remote_check.check(mcp_url, retries=1, tools=("get_criterion",))
    assert passed


# --- remote_check --page (feature 004, research R10; T056) -------------------------------------------------------


class FakeRunner:
    def __init__(self, *exits: int) -> None:
        self.exits = list(exits)
        self.calls: list[tuple[list[str], dict[str, str], Path]] = []

    def __call__(self, command: Sequence[str], env: Mapping[str, str], cwd: Path) -> int:
        self.calls.append((list(command), dict(env), cwd))
        return self.exits.pop(0)


def test_q06_page_check_runs_live_spec() -> None:
    runner = FakeRunner(0)
    passed, message = remote_check.page_check("https://a11y.example.com/mcp", runner=runner, sleep=lambda _: None)
    assert passed
    [(command, env, cwd)] = runner.calls
    assert command == ["npx", "playwright", "test", "e2e/live-check.spec.ts", "--project=chromium"]
    assert env["BASE_URL"] == "https://a11y.example.com"
    assert cwd == remote_check.WEB_DIR
    assert "Page check passed" in message
    assert "scanned its own address" in message


def test_q06_page_check_retries_then_passes() -> None:
    sleeps: list[float] = []
    runner = FakeRunner(1, 0)
    passed, _ = remote_check.page_check("https://a11y.example.com/mcp", runner=runner, delay=3, sleep=sleeps.append)
    assert passed
    assert len(runner.calls) == 2
    assert sleeps == [3]


def test_q07_page_check_fails() -> None:
    runner = FakeRunner(1, 1, 1)
    passed, message = remote_check.page_check(
        "https://a11y.example.com/mcp", runner=runner, retries=3, sleep=lambda _: None
    )
    assert not passed
    assert "Page check failed after 3 attempts" in message


def test_q07_main_with_page(mcp_url: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    results = iter([(False, "Page check failed after 3 attempts: reason.")])
    monkeypatch.setattr(remote_check, "page_check", lambda url: next(results))
    assert remote_check.main(["--url", mcp_url, "--retries", "1", "--page"]) == 1
    assert "Page check failed" in capsys.readouterr().out


def test_serves_page(tmp_path: Path) -> None:
    scan = tmp_path / "scan"
    scan.mkdir()
    (scan / "index.html").write_text(f"<!doctype html><title>x</title><h1>{remote_check.SCAN_PAGE_MARK}</h1>")
    lookup = tmp_path / "lookup"
    lookup.mkdir()
    (lookup / "index.html").write_text("<!doctype html><title>WCAG lookup</title>", encoding="utf-8")
    with running_server(web_dir=scan) as url:
        assert remote_check.serves_page(f"{url}/mcp") is True
    with running_server(web_dir=lookup) as url:
        assert remote_check.serves_page(f"{url}/mcp") is False  # feature 003's page
    with running_server() as url:
        assert remote_check.serves_page(f"{url}/mcp") is False
    assert remote_check.serves_page(f"http://127.0.0.1:{free_port()}/mcp") is False


# --- burst_check (US2) -------------------------------------------------------------------------------------------


def scripted_transport(burst: list[int], later: int) -> httpx2.MockTransport:
    """Answers the burst with the given statuses in order, then `later` for the request after the pause."""
    answers = [*burst, later]

    def handle(request: httpx2.Request) -> httpx2.Response:
        assert request.headers["MCP-Protocol-Version"] == "2025-06-18"
        return httpx2.Response(answers.pop(0))

    return httpx2.MockTransport(handle)


def run_burst(burst: list[int], later: int = 200) -> int:
    transport = scripted_transport(burst, later)
    return burst_check.main(["--url", "https://a11y.example.com/mcp", "--seconds", "0", "--pause", "0"], transport)


def test_b01_limit_enforced(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_burst([200] * 10 + [429] * 20) == 0
    out = capsys.readouterr().out
    assert "Of 30 requests, 10 succeeded and 20 were refused as too many (429)." in out
    assert "after the pause succeeded" in out
    assert "Burst check passed." in out


def test_b01_later_request_refused(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_burst([200] * 10 + [429] * 20, later=429) == 1
    assert "got status 429, not success" in capsys.readouterr().out


def test_b02_limit_not_enforced(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_burst([200] * 30) == 1
    out = capsys.readouterr().out
    assert "30 succeeded" in out
    assert "The limit was not enforced" in out


@pytest.mark.parametrize(("succeeded", "status"), [(13, 0), (14, 1)])
def test_b02_boundary(succeeded: int, status: int) -> None:
    # 13 is the live result: burst 10, about 2 s of refill, and AWS's best-effort tolerance (SC-003).
    assert run_burst([200] * succeeded + [429] * (30 - succeeded)) == status


def test_b03_server_errors(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_burst([200] * 10 + [429] * 18 + [500] * 2) == 1
    out = capsys.readouterr().out
    assert "2 got status 500" in out
    assert "2 server errors" in out
    assert "Burst check failed." in out
