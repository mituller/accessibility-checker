"""T020: headless Chromium behind the egress proxy, with axe-core (research R3, R4; ADR-0007; SC-001, SC-004).

Needs the Chromium headless shell: `uv run playwright install --only-shell chromium`.
"""

import asyncio
import json
import socket
import threading
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest

from a11y_audit.domain.scan.address import LOOPBACK_ALLOWED, ScanTarget
from a11y_audit.domain.scan.browser import CHROMIUM_ARGS, ScanFailure, browser_env, scan_html, scan_url
from a11y_audit.domain.scan.limits import LIMITS
from a11y_audit.domain.scan.mapping import AxeData, load_axe
from a11y_audit.domain.wcag_data import load_wcag
from scan_site import PAGE_NAMES, PAGES, fixture_site

pytestmark = [pytest.mark.scan, pytest.mark.anyio]

TARGET = ScanTarget("2.2", "AA")


@pytest.fixture(scope="module")
def axe() -> AxeData:
    return load_axe(load_wcag()[1])


@pytest.fixture(scope="module")
def rules(axe: AxeData) -> tuple[str, ...]:
    return axe.rule_map.rules_to_run(TARGET)


@pytest.fixture(scope="module")
def site() -> Iterator[str]:
    with fixture_site() as url:
        yield url


async def scan(site_url: str, path: str, axe: AxeData, rules: tuple[str, ...], **kw: Any):
    deadline = asyncio.get_running_loop().time() + LIMITS.total_seconds
    return await scan_url(
        f"{site_url}{path}", axe_script=axe.script, rules=rules, deadline=deadline, policy=LOOPBACK_ALLOWED, **kw
    )


def found(raw: dict[str, Any], axe: AxeData, kind: str = "violations") -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for item in raw[kind]:
        rule = axe.rule_map.rules[item["id"]]
        pairs.update((c, rule.id) for c in rule.criteria)
        if rule.best_practice:
            pairs.add(("best-practice", rule.id))
    return pairs


def test_browser_env_is_scrubbed() -> None:
    env = {
        "PATH": "/usr/bin",
        "HOME": "/tmp",
        "AWS_ACCESS_KEY_ID": "x",
        "AWS_SECRET_ACCESS_KEY": "x",
        "AWS_SESSION_TOKEN": "x",
        "AWS_LAMBDA_FUNCTION_NAME": "f",
        "AWS_LAMBDA_RUNTIME_API": "127.0.0.1:9001",
        "LAMBDA_TASK_ROOT": "/var/task",
        "_HANDLER": "h",
        "A11Y_SCAN_LIMIT_TABLE": "t",
    }
    assert browser_env(env) == {"PATH": "/usr/bin", "HOME": "/tmp"}


def test_no_zygote_for_lambda() -> None:
    # Lambda refuses the zygote's credential change, so every page would crash (first deploy of feature 004).
    assert "--no-zygote" in CHROMIUM_ARGS
    assert "--single-process" not in CHROMIUM_ARGS  # also crashes on Lambda


async def test_scan_html_finds_known_failure(axe: AxeData, rules: tuple[str, ...]) -> None:
    result = await scan_html(
        '<!doctype html><html lang="en"><title>t</title><main><img src="x.png"></main></html>',
        axe_script=axe.script,
        rules=rules,
    )
    assert ("1.1.1", "image-alt") in found(result.axe, axe)
    assert result.facts.title == "t"
    ran = (
        set(result.axe["passes"])
        | set(result.axe["inapplicable"])
        | {i["id"] for i in result.axe["violations"] + result.axe["incomplete"]}
    )
    assert "target-size" in ran
    assert "p-as-heading" not in ran


@pytest.mark.parametrize("name", PAGE_NAMES)
async def test_fixture_pages(name: str, site: str, axe: AxeData, rules: tuple[str, ...]) -> None:
    expected = json.loads((PAGES / name / "expected.json").read_text(encoding="utf-8"))
    result = await scan(site, f"/{name}/index.html", axe, rules)
    violations = found(result.axe, axe)
    for failure in expected["failures"]:
        assert (failure["criterion"], failure["rule"]) in violations, name
    review = found(result.axe, axe, "incomplete")
    for item in expected["needs_review"]:
        assert (item["criterion"], item["rule"]) in review, name
    for rule in expected["best_practice"]:
        assert ("best-practice", rule) in violations, name
    assert result.facts.unscanned_frames == expected["unscanned_frames"]
    assert result.facts.http_status == 200
    assert result.facts.loaded_fully
    assert result.facts.bytes_loaded > 0
    if not expected["failures"]:
        assert {c for c, _ in violations} <= {"best-practice"}, violations


async def test_redirects_are_followed(site: str, axe: AxeData, rules: tuple[str, ...]) -> None:
    result = await scan(site, "/redirect/5", axe, rules)
    assert result.redirects == 5
    assert result.final_url.endswith("/clean/index.html")


@pytest.mark.parametrize(
    ("path", "reason", "status"),
    [
        ("/redirect/6", "too_many_redirects", None),
        ("/to-private", "address_not_allowed", None),
        ("/missing", "error_status", 404),
        ("/plain", "not_html", None),
    ],
)
async def test_failures(
    site: str, axe: AxeData, rules: tuple[str, ...], path: str, reason: str, status: int | None
) -> None:
    with pytest.raises(ScanFailure) as caught:
        await scan(site, path, axe, rules)
    assert caught.value.reason == reason
    assert caught.value.status == status


async def test_name_that_does_not_resolve(axe: AxeData, rules: tuple[str, ...]) -> None:
    deadline = asyncio.get_running_loop().time() + LIMITS.total_seconds
    with pytest.raises(ScanFailure) as caught:
        await scan_url("https://no-such-host.invalid/", axe_script=axe.script, rules=rules, deadline=deadline)
    assert caught.value.reason == "unreachable"


async def test_slow_page_times_out(site: str, axe: AxeData, rules: tuple[str, ...]) -> None:
    with pytest.raises(ScanFailure) as caught:
        await scan(site, "/hang", axe, rules, limits=replace(LIMITS, navigation_seconds=2.0))
    assert caught.value.reason == "timed_out"


class Listener:
    """Counts connections on a loopback port; the scanned page must never reach it."""

    def __init__(self, port: int = 0) -> None:
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", port))
        self.sock.listen()
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.hits = 0
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except OSError:
                continue
            self.hits += 1
            conn.close()

    def close(self) -> None:
        self._stop.set()
        self.sock.close()


async def test_page_cant_reach_private_addresses(axe: AxeData, rules: tuple[str, ...]) -> None:
    """Plan Constitution Check VI, ADR-0007: scripts, images, frames and WebSockets on the page are all refused."""
    local = Listener()
    try:
        runtime_api = Listener(9001)
    except OSError:
        pytest.skip("port 9001 is in use on this machine")
    targets = [
        f"http://127.0.0.1:{local.port}/",
        "http://localhost:9001/2018-06-01/runtime/invocation/next",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.1.2.3/",
    ]
    tags = "".join(
        f'<img src="{u}img"><script src="{u}js"></script><iframe title="f" src="{u}frame"></iframe>' for u in targets
    )
    probes = json.dumps(targets)
    script = (
        f"<script>for (const u of {probes}) {{ fetch(u).catch(() => {{}});"
        " try { new WebSocket(u.replace('http', 'ws')); } catch (e) {} }</script>"
    )
    html = f'<!doctype html><html lang="en"><title>probe</title><main>{tags}{script}</main></html>'
    try:
        result = await scan_html(html, axe_script=axe.script, rules=rules)
        await asyncio.sleep(0.5)
    finally:
        local.close()
        runtime_api.close()
    assert local.hits == 0
    assert runtime_api.hits == 0
    assert {"127.0.0.1", "localhost", "169.254.169.254", "10.1.2.3"} <= set(result.refused_hosts)
