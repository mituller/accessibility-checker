"""T025: one scan end to end with a fake browser, resolver, limiter and clock (contracts/scan_page.md)."""

from typing import Any

import pytest

from a11y_audit.domain.models import InputError
from a11y_audit.domain.scan.address import ScanTarget
from a11y_audit.domain.scan.browser import PageFacts, PageScan, ScanFailure
from a11y_audit.domain.scan.limiter import Admission, LimitUnavailable, MemoryLimiter
from a11y_audit.domain.scan.limits import LIMITS
from a11y_audit.domain.scan.mapping import AxeData, load_axe
from a11y_audit.domain.scan.messages import BUSY_MESSAGE, DAILY_LIMIT_MESSAGE, NOT_LOADED_FULLY, message_for
from a11y_audit.domain.scan.scanner import Scanner
from a11y_audit.domain.wcag_data import load_wcag

pytestmark = pytest.mark.anyio
T0 = 1_800_000_000.0
PUBLIC = "93.184.215.14"


@pytest.fixture(scope="module")
def axe() -> AxeData:
    return load_axe(load_wcag()[1])


class Clock:
    def __init__(self, now: float = T0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class FakeBrowser:
    def __init__(self, result: PageScan | Exception | None = None) -> None:
        self.result = result
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, url: str, **kw: Any) -> PageScan:
        self.calls.append({"url": url, **kw})
        if isinstance(self.result, Exception):
            raise self.result
        return self.result or page_scan(url)


def page_scan(url: str, *, violations: list[dict[str, Any]] | None = None, loaded: bool = True, frames: int = 0):
    raw = {"violations": violations or [], "incomplete": [], "passes": ["html-has-lang"], "inapplicable": []}
    return PageScan(final_url=url, facts=PageFacts(200, "Home", loaded, frames, 1234), axe=raw)


async def resolve_public(host: str, port: int) -> list[str]:
    answers = {"example.com": [PUBLIC], "internal.example": ["10.0.0.5"]}
    if host not in answers:
        raise OSError("not found")
    return answers[host]


class CountingLimiter(MemoryLimiter):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def try_start(self, now: float) -> Admission:
        self.calls += 1
        return super().try_start(now)


def scanner(axe: AxeData, browser: FakeBrowser | None = None, **kw: Any) -> Scanner:
    return Scanner(axe=axe, browse=browser or FakeBrowser(), resolver=resolve_public, clock=kw.pop("clock", Clock()),
                   **kw)  # fmt: skip


async def test_completed_scan(axe: AxeData) -> None:
    browser = FakeBrowser()
    result = await scanner(axe, browser).scan("example.com", ScanTarget())
    assert result.outcome == "completed"
    assert result.reason is None
    assert result.requested_url == "https://example.com/"
    assert result.final_url == "https://example.com/"
    assert result.page is not None and result.page.bytes_loaded == 1234
    assert result.summary is not None and result.message == result.summary.text
    assert result.criteria
    assert result.engine.version == "4.14.1"
    assert result.scanned_at.tzinfo is not None
    call = browser.calls[0]
    assert call["rules"] == axe.rule_map.rules_to_run(ScanTarget())
    assert call["axe_script"] == axe.script


async def test_not_loaded_fully_and_frames_noted(axe: AxeData) -> None:
    browser = FakeBrowser(page_scan("https://example.com/", loaded=False, frames=2))
    result = await scanner(axe, browser).scan("https://example.com/", ScanTarget())
    assert result.outcome == "completed"
    assert NOT_LOADED_FULLY in result.message
    assert "2 frames from other sites weren't scanned." in result.message


@pytest.mark.parametrize(
    ("url", "outcome", "reason"),
    [
        ("ftp://example.com/", "refused", "invalid_address"),
        ("https://", "refused", "invalid_address"),
        ("https://example.com:8080/", "refused", "invalid_address"),
        ("https://internal.example/", "refused", "address_not_allowed"),
        ("http://127.0.0.1/", "refused", "address_not_allowed"),
        ("http://169.254.169.254/latest/meta-data/", "refused", "address_not_allowed"),
        ("https://nowhere.example/", "failed", "unreachable"),
    ],
)
async def test_address_problems_dont_scan_or_count(axe: AxeData, url: str, outcome: str, reason: str) -> None:
    browser, limiter = FakeBrowser(), CountingLimiter()
    result = await scanner(axe, browser, limiter=limiter).scan(url, ScanTarget())
    assert (result.outcome, result.reason) == (outcome, reason)
    assert result.message == message_for(reason)  # type: ignore[arg-type]
    assert browser.calls == []
    assert limiter.calls == 0
    assert result.criteria == () and result.summary is None and result.page is None


@pytest.mark.parametrize("text", ["", "   ", "x" * 2001])
async def test_empty_or_too_long_is_input_error(axe: AxeData, text: str) -> None:
    with pytest.raises(InputError):
        await scanner(axe).scan(text, ScanTarget())


async def test_busy_after_ten_a_minute(axe: AxeData) -> None:
    clock = Clock()
    s = scanner(axe, clock=clock)
    for _ in range(LIMITS.scans_per_minute):
        assert (await s.scan("example.com", ScanTarget())).outcome == "completed"
    result = await s.scan("example.com", ScanTarget())
    assert (result.outcome, result.reason, result.message) == ("busy", None, BUSY_MESSAGE)
    clock.now += 61
    assert (await s.scan("example.com", ScanTarget())).outcome == "completed"


async def test_daily_limit(axe: AxeData) -> None:
    clock = Clock()
    browser = FakeBrowser()
    s = scanner(axe, browser, clock=clock, limiter=MemoryLimiter(per_day=2))
    for _ in range(2):
        assert (await s.scan("example.com", ScanTarget())).outcome == "completed"
    clock.now += 61
    result = await s.scan("example.com", ScanTarget())
    assert (result.outcome, result.reason, result.message) == ("busy", None, DAILY_LIMIT_MESSAGE)
    assert len(browser.calls) == 2  # the refused scan never opened the page


async def test_limit_store_down(axe: AxeData) -> None:
    class Down:
        def try_start(self, now: float) -> Admission:
            raise LimitUnavailable("no table")

    browser = FakeBrowser()
    result = await scanner(axe, browser, limiter=Down()).scan("example.com", ScanTarget())
    assert (result.outcome, result.reason) == ("failed", "limit_unavailable")
    assert browser.calls == []


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (ScanFailure("address_not_allowed", final_url="http://10.0.0.1/"), "address_not_allowed"),
        (ScanFailure("unreachable"), "unreachable"),
        (ScanFailure("error_status", status=503, final_url="https://example.com/"), "error_status"),
        (ScanFailure("not_html"), "not_html"),
        (ScanFailure("too_large"), "too_large"),
        (ScanFailure("too_many_redirects"), "too_many_redirects"),
        (ScanFailure("timed_out"), "timed_out"),
        (ScanFailure("engine_error"), "engine_error"),
        (RuntimeError("browser crashed"), "engine_error"),
    ],
)
async def test_browser_failures(axe: AxeData, failure: Exception, reason: str) -> None:
    result = await scanner(axe, FakeBrowser(failure)).scan("example.com", ScanTarget())
    assert result.reason == reason
    assert result.outcome == ("refused" if reason == "address_not_allowed" else "failed")
    assert result.criteria == () and result.summary is None


async def test_error_status_keeps_the_status(axe: AxeData) -> None:
    failure = ScanFailure("error_status", status=404, final_url="https://example.com/gone")
    result = await scanner(axe, FakeBrowser(failure)).scan("example.com", ScanTarget())
    assert result.page is not None and result.page.http_status == 404
    assert "status 404" in result.message
    assert result.final_url == "https://example.com/gone"


async def test_cold_start_shortens_the_budget(axe: AxeData) -> None:
    browser, clock = FakeBrowser(), Clock()
    import asyncio

    loop_now = asyncio.get_running_loop().time()
    await scanner(axe, browser, clock=clock).scan("example.com", ScanTarget(), arrived_at=T0 - 8)
    left = browser.calls[0]["deadline"] - loop_now
    assert LIMITS.total_seconds - 8 - 1 < left <= LIMITS.total_seconds - 8 + 0.5


async def test_too_little_time_left_is_timed_out(axe: AxeData) -> None:
    browser = FakeBrowser()
    result = await scanner(axe, browser).scan("example.com", ScanTarget(), arrived_at=T0 - 21)
    assert (result.outcome, result.reason) == ("failed", "timed_out")
    assert browser.calls == []


async def test_proxy_policy_and_limits_reach_the_browser(axe: AxeData) -> None:
    browser = FakeBrowser()
    s = scanner(axe, browser)
    await s.scan("example.com", ScanTarget("2.0", "A"))
    call = browser.calls[0]
    assert call["policy"] is s.policy
    assert call["resolver"] is resolve_public
    assert call["limits"] is LIMITS
    assert call["rules"] == axe.rule_map.rules_to_run(ScanTarget("2.0", "A"))
