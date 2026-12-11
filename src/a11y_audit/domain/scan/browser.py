"""Load one page in headless Chromium behind the egress proxy and run axe-core on it (research R3, R4; ADR-0007).

One browser per scan: it starts with a scrubbed environment, sends every request through the scan's `EgressProxy`,
and is closed with its profile when the scan ends. The result here is axe's raw output plus `PageFacts`; turning it
into criteria is results.py's job.
"""

import asyncio
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from playwright.async_api import Browser, BrowserContext, Frame, Page, Response, async_playwright
from playwright.async_api import Error as PlaywrightError

from a11y_audit.domain.scan.address import PUBLIC_ONLY, AddressPolicy, Resolver, system_resolve
from a11y_audit.domain.scan.limits import LIMITS, ScanLimits
from a11y_audit.domain.scan.messages import ScanErrorReason
from a11y_audit.domain.scan.proxy import EgressProxy, ProxyStats, Refusal

USER_AGENT_SUFFIX = "a11y-audit-scanner (+https://github.com/mituller/accessibility-checker)"
MAX_TITLE_CHARS = 200
HTML_TYPES = ("text/html", "application/xhtml+xml")

# Only these variables reach the browser: no AWS credentials, no Lambda runtime variables (ADR-0007).
_ENV_KEEP = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "FONTCONFIG_PATH", "FONTCONFIG_FILE", "LD_LIBRARY_PATH")

CHROMIUM_ARGS = (
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--disable-dev-shm-usage",
    # Lambda forbids the credential change Chromium's zygote makes before forking ("credentials.cc: Operation not
    # permitted"), so with a zygote every new page crashes ("Target crashed"). Without one, child processes are
    # started directly; measured on Lambda: about 7 s for the first launch from a cold image, then 1 s. Used
    # everywhere, so local runs and the container test the same browser setup as Lambda. (--single-process also
    # avoids the zygote, but crashes on Lambda.)
    "--no-zygote",
    "--disable-gpu",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-domain-reliability",
    "--disable-sync",
    "--metrics-recording-only",
    "--mute-audio",
)

# Runs in the page after axe is loaded. Nodes are trimmed to what results.py needs.
_RUN_AXE = """
async ({ rules, iframes }) => {
  const r = await axe.run(document, {
    runOnly: { type: 'rule', values: rules },
    resultTypes: ['violations', 'incomplete'],
    iframes,
    elementRef: false, selectors: true, ancestry: false, xpath: false, absolutePaths: false,
  });
  const trim = (items) => items.map((i) => ({
    id: i.id, impact: i.impact, help: i.help, helpUrl: i.helpUrl, tags: i.tags,
    nodes: i.nodes.map((n) => ({ html: n.html, target: n.target, failureSummary: n.failureSummary ?? null })),
  }));
  return {
    violations: trim(r.violations),
    incomplete: trim(r.incomplete),
    passes: r.passes.map((i) => i.id),
    inapplicable: r.inapplicable.map((i) => i.id),
    testEngine: r.testEngine,
  };
}
"""
_LOAD_AXE = "(source) => { (0, eval)(source); return typeof axe === 'object'; }"


class ScanFailure(Exception):
    """The page couldn't be scanned. `reason` is the data-model.md ScanErrorReason."""

    def __init__(
        self, reason: ScanErrorReason, *, status: int | None = None, final_url: str | None = None, detail: str = ""
    ) -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason: ScanErrorReason = reason
        self.status = status
        self.final_url = final_url


@dataclass(frozen=True, slots=True)
class PageFacts:
    """data-model.md PageFacts."""

    http_status: int
    title: str
    loaded_fully: bool
    unscanned_frames: int
    bytes_loaded: int


@dataclass(frozen=True, slots=True)
class PageScan:
    final_url: str
    facts: PageFacts
    axe: dict[str, Any]
    redirects: int = 0
    refused_hosts: tuple[str, ...] = ()


def browser_env(source: dict[str, str] | None = None) -> dict[str, str]:
    """The environment the browser runs with: a short allow-list, so no credentials or runtime variables leak."""
    env = os.environ if source is None else source
    return {k: env[k] for k in _ENV_KEEP if k in env}


def _origin(url: str) -> tuple[str, str, int | None]:
    parts = urlsplit(url)
    return (parts.scheme, (parts.hostname or "").lower(), parts.port)


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


@asynccontextmanager
async def _browser(proxy_port: int, launch_timeout: float) -> AsyncGenerator[Browser]:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            chromium_sandbox=False,
            args=list(CHROMIUM_ARGS),
            env=dict[str, str | float | bool](browser_env()),
            proxy={"server": f"http://127.0.0.1:{proxy_port}", "bypass": "<-loopback>"},
            timeout=launch_timeout * 1000,
        )
        try:
            yield browser
        finally:
            await browser.close()


async def _new_context(browser: Browser, limits: ScanLimits) -> BrowserContext:
    width, height = limits.viewport
    probe = await browser.new_context()
    try:
        page = await probe.new_page()
        agent = str(await page.evaluate("navigator.userAgent"))
    finally:
        await probe.close()
    context = await browser.new_context(
        viewport={"width": width, "height": height},
        locale="en-US",
        user_agent=f"{agent} {USER_AGENT_SUFFIX}",
        service_workers="block",
        accept_downloads=False,
        bypass_csp=True,
    )
    context.set_default_timeout(limits.navigation_seconds * 1000)
    return context


async def _run_axe(page: Page, axe_script: str, rules: tuple[str, ...]) -> tuple[dict[str, Any], int]:
    """Load axe into the main frame and same-origin frames, run it, and count frames from other sites."""
    main_origin = _origin(page.url)
    same: list[Frame] = []
    unscanned = 0
    for frame in page.frames:
        if frame is page.main_frame:
            continue
        url = frame.url
        if url in ("", "about:blank", "about:srcdoc") or _origin(url) == main_origin:
            same.append(frame)
        else:
            unscanned += 1
    if not await page.main_frame.evaluate(_LOAD_AXE, axe_script):
        raise ScanFailure("engine_error", detail="axe didn't load")
    for frame in same:
        try:
            await frame.evaluate(_LOAD_AXE, axe_script)
        except PlaywrightError:
            unscanned += 1  # the frame went away or can't be entered
    raw: dict[str, Any] = await page.evaluate(_RUN_AXE, {"rules": list(rules), "iframes": bool(same)})
    return raw, unscanned


async def _title(page: Page) -> str:
    try:
        return (await page.title()).strip()[:MAX_TITLE_CHARS]
    except PlaywrightError:
        return ""


async def scan_url(
    url: str,
    *,
    axe_script: str,
    rules: tuple[str, ...],
    deadline: float,
    policy: AddressPolicy = PUBLIC_ONLY,
    resolver: Resolver = system_resolve,
    limits: ScanLimits = LIMITS,
) -> PageScan:
    """Scan one page. `deadline` is an `asyncio` loop time by which the scan must end (ScanLimits.total_seconds).

    Raises ScanFailure with a data-model.md ScanErrorReason when the page can't be scanned.
    """
    loop = asyncio.get_running_loop()
    proxy = EgressProxy(policy=policy, resolver=resolver, max_bytes=limits.max_bytes)
    await proxy.start()
    try:
        async with asyncio.timeout_at(deadline):
            return await _scan(url, proxy, axe_script, rules, deadline, limits, loop)
    except TimeoutError as exc:
        raise ScanFailure("timed_out", detail="the scan ran out of time") from exc
    finally:
        await proxy.close()


async def _scan(
    url: str,
    proxy: EgressProxy,
    axe_script: str,
    rules: tuple[str, ...],
    deadline: float,
    limits: ScanLimits,
    loop: asyncio.AbstractEventLoop,
) -> PageScan:
    def remaining() -> float:
        return deadline - loop.time()

    async with _browser(proxy.port, max(1.0, remaining())) as browser:
        context = await _new_context(browser, limits)
        page = await context.new_page()
        navigations: list[str] = []
        page.on(
            "request",
            lambda r: navigations.append(r.url) if r.is_navigation_request() and r.frame == page.main_frame else None,
        )
        nav_seconds = min(limits.navigation_seconds, remaining() - limits.min_check_seconds)
        if nav_seconds <= 0:
            raise ScanFailure("timed_out", detail="no time left to load the page")
        nav_ms = nav_seconds * 1000
        nav_start = loop.time()
        try:
            response = await page.goto(url, wait_until="commit", timeout=nav_ms)
        except PlaywrightError as exc:
            raise _navigation_failure(exc, navigations, proxy.stats, url) from exc
        if response is None:
            raise ScanFailure("unreachable", detail="no response")
        _check_response(response, navigations, proxy.stats, limits)

        loaded_fully = True
        left_ms = max(1.0, nav_ms - (loop.time() - nav_start) * 1000)
        try:
            await page.wait_for_load_state("load", timeout=left_ms)
        except PlaywrightError:
            loaded_fully = False
            state = await _ready_state(page)
            if state not in ("interactive", "complete"):
                raise ScanFailure("timed_out", final_url=page.url, detail="the page didn't load in time") from None
        if loaded_fully:
            try:
                settle = min(limits.settle_seconds, remaining() - limits.min_check_seconds)
                if settle > 0:
                    await page.wait_for_load_state("networkidle", timeout=settle * 1000)
            except PlaywrightError:
                pass  # still busy: scan what's there
        if proxy.stats.exceeded:
            raise ScanFailure("too_large", final_url=page.url)
        try:
            raw, unscanned = await _run_axe(page, axe_script, rules)
        except ScanFailure:
            raise
        except PlaywrightError as exc:
            if proxy.stats.exceeded:
                raise ScanFailure("too_large", final_url=page.url) from exc
            raise ScanFailure("engine_error", final_url=page.url, detail=str(exc).splitlines()[0]) from exc
        facts = PageFacts(
            http_status=response.status,
            title=await _title(page),
            loaded_fully=loaded_fully,
            unscanned_frames=unscanned,
            bytes_loaded=proxy.stats.bytes,
        )
        return PageScan(
            final_url=page.url,
            facts=facts,
            axe=raw,
            redirects=_redirect_count(response),
            refused_hosts=_refused_hosts(proxy.stats),
        )


async def _ready_state(page: Page) -> str:
    try:
        return str(await page.evaluate("document.readyState"))
    except PlaywrightError:
        return "loading"


def _redirect_count(response: Response) -> int:
    count, request = 0, response.request.redirected_from
    while request is not None:
        count += 1
        request = request.redirected_from
    return count


def _refused_hosts(stats: ProxyStats) -> tuple[str, ...]:
    return tuple(dict.fromkeys(r.host for r in stats.refusals))


def _refusal_in(navigations: list[str], stats: ProxyStats) -> Refusal | None:
    """The proxy's refusal of a host the page itself (not a subresource) was loaded from, if any."""
    return next((r for r in (stats.refused(_host(u)) for u in navigations) if r), None)


def _refusal_failure(refusal: Refusal, final: str) -> ScanFailure:
    if refusal.reason == "does_not_resolve":
        return ScanFailure("unreachable", final_url=final, detail="the name doesn't resolve")
    return ScanFailure("address_not_allowed", final_url=final)


def _navigation_failure(exc: PlaywrightError, navigations: list[str], stats: ProxyStats, url: str) -> ScanFailure:
    message = str(exc)
    final = navigations[-1] if navigations else url
    refusal = _refusal_in(navigations or [url], stats)
    if refusal:
        return _refusal_failure(refusal, final)
    if stats.exceeded:
        return ScanFailure("too_large", final_url=final)
    if "ERR_TOO_MANY_REDIRECTS" in message:
        return ScanFailure("too_many_redirects", final_url=final)
    if "Timeout" in message or "ERR_TIMED_OUT" in message:
        return ScanFailure("timed_out", final_url=final)
    if "net::ERR_ABORTED" in message:
        # A download or a response Chromium won't render as a page.
        return ScanFailure("not_html", final_url=final)
    return ScanFailure("unreachable", final_url=final, detail=message.splitlines()[0])


def _check_response(response: Response, navigations: list[str], stats: ProxyStats, limits: ScanLimits) -> None:
    final = response.url
    if _redirect_count(response) > limits.max_redirects:
        raise ScanFailure("too_many_redirects", final_url=final)
    refusal = _refusal_in(navigations, stats)
    if refusal:
        raise _refusal_failure(refusal, final)
    if response.status >= 400:
        raise ScanFailure("error_status", status=response.status, final_url=final)
    content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
    if content_type not in HTML_TYPES:
        raise ScanFailure("not_html", final_url=final)


async def scan_html(
    html: str, *, axe_script: str, rules: tuple[str, ...], timeout: float = 20.0, limits: ScanLimits = LIMITS
) -> PageScan:
    """Scan markup set straight into a page, with no network (the self-test and tests). Every request the markup
    makes still goes through a proxy that allows only public addresses."""
    proxy = EgressProxy(policy=PUBLIC_ONLY, resolver=system_resolve, max_bytes=limits.max_bytes)
    await proxy.start()
    try:
        async with asyncio.timeout(timeout), _browser(proxy.port, timeout) as browser:
            context = await _new_context(browser, limits)
            page = await context.new_page()
            await page.set_content(html, wait_until="load")
            raw, unscanned = await _run_axe(page, axe_script, rules)
            facts = PageFacts(
                http_status=200,
                title=await _title(page),
                loaded_fully=True,
                unscanned_frames=unscanned,
                bytes_loaded=proxy.stats.bytes,
            )
            return PageScan(final_url="about:blank", facts=facts, axe=raw, refused_hosts=_refused_hosts(proxy.stats))
    finally:
        await proxy.close()
