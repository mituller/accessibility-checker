"""One scan, from the address entered to a `ScanResult` (research R1, R3-R6; contracts/scan_page.md).

Order: normalize the address, check where it points, take a place in the shared limit, then load and check the
page with what is left of the 25-second budget. Refused addresses never count against the limit (R6), and the
proxy and browser are closed on every path (browser.py).
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from a11y_audit.domain.scan.address import (
    PUBLIC_ONLY,
    AddressPolicy,
    InvalidAddress,
    Resolver,
    ScanTarget,
    check_host,
    host_and_port,
    normalize_url,
    system_resolve,
)
from a11y_audit.domain.scan.browser import PageFacts, PageScan, ScanFailure, scan_url
from a11y_audit.domain.scan.limiter import LimitUnavailable, MemoryLimiter, ScanLimiter
from a11y_audit.domain.scan.limits import LIMITS, ScanLimits
from a11y_audit.domain.scan.mapping import AxeData
from a11y_audit.domain.scan.messages import (
    BUSY_MESSAGE,
    DAILY_LIMIT_MESSAGE,
    NOT_LOADED_FULLY,
    REFUSED_REASONS,
    ScanErrorReason,
    message_for,
)
from a11y_audit.domain.scan.results import EngineInfo, ScanResult, build_results

logger = logging.getLogger(__name__)

# Loads and checks one page; the real one is browser.scan_url. Tests pass a fake.
Browse = Callable[..., Awaitable[PageScan]]


def unscanned_frames_note(count: int) -> str:
    if count == 1:
        return "1 frame from another site wasn't scanned."
    return f"{count} frames from other sites weren't scanned."


@dataclass(slots=True)
class Scanner:
    axe: AxeData
    limiter: ScanLimiter = field(default_factory=MemoryLimiter)
    policy: AddressPolicy = PUBLIC_ONLY
    resolver: Resolver = system_resolve
    limits: ScanLimits = LIMITS
    browse: Browse = scan_url
    # Wall-clock seconds: when the request arrived, the limit's window and `scanned_at`.
    clock: Callable[[], float] = time.time

    async def scan(self, url_text: str, target: ScanTarget, *, arrived_at: float | None = None) -> ScanResult:
        """Scan one page. Raises InputError for empty or too-long input (a tool error, not a result).

        `arrived_at` is when the request reached the function (wall-clock seconds), so time spent on a cold start
        comes out of the budget; it defaults to now.
        """
        started = self.clock()
        arrived = min(arrived_at, started) if arrived_at is not None else started
        try:
            url = normalize_url(url_text)
        except InvalidAddress:
            return self._ended(url_text.strip(), target, "invalid_address")

        host, port = host_and_port(url)
        check = await check_host(host, port, policy=self.policy, resolver=self.resolver)
        if not check.allowed:
            reason: ScanErrorReason = {
                "does_not_resolve": "unreachable",
                "private_address": "address_not_allowed",
            }.get(check.reason or "", "invalid_address")  # type: ignore[assignment]
            return self._ended(url, target, reason)

        try:
            admission = await asyncio.to_thread(self.limiter.try_start, self.clock())
        except LimitUnavailable:
            logger.exception("scan limit unavailable", extra={"fields": {"event": "scan_limit_unavailable"}})
            return self._ended(url, target, "limit_unavailable")
        if admission == "busy":
            return self._ended(url, target, None, outcome="busy", message=BUSY_MESSAGE)
        if admission == "daily_limit":
            logger.info("daily scan limit reached", extra={"fields": {"event": "scan_daily_limit"}})
            return self._ended(url, target, None, outcome="busy", message=DAILY_LIMIT_MESSAGE)

        left = self.limits.total_seconds - (self.clock() - arrived)
        if left < self.limits.min_check_seconds + 1:
            return self._ended(url, target, "timed_out")
        deadline = asyncio.get_running_loop().time() + left
        try:
            page = await self.browse(
                url,
                axe_script=self.axe.script,
                rules=self.axe.rule_map.rules_to_run(target),
                deadline=deadline,
                policy=self.policy,
                resolver=self.resolver,
                limits=self.limits,
            )
        except ScanFailure as failure:
            facts = None
            if failure.status is not None:
                facts = PageFacts(failure.status, "", loaded_fully=False, unscanned_frames=0, bytes_loaded=0)
            return self._ended(url, target, failure.reason, status=failure.status, final_url=failure.final_url,
                               page=facts)  # fmt: skip
        except Exception:
            logger.exception("scan failed", extra={"fields": {"event": "scan_engine_error"}})
            return self._ended(url, target, "engine_error")
        return self._completed(url, target, page)

    def _completed(self, url: str, target: ScanTarget, page: PageScan) -> ScanResult:
        criteria, best, summary = build_results(page.axe, self.axe.rule_map, target, self.limits)
        notes = [summary.text]
        if not page.facts.loaded_fully:
            notes.append(NOT_LOADED_FULLY)
        if page.facts.unscanned_frames:
            notes.append(unscanned_frames_note(page.facts.unscanned_frames))
        return ScanResult(
            outcome="completed",
            reason=None,
            message=" ".join(notes),
            requested_url=url,
            final_url=page.final_url,
            target=target,
            scanned_at=self._now(),
            page=page.facts,
            summary=summary,
            criteria=criteria,
            best_practices=best,
            engine=EngineInfo.of(self.axe.manifest),
        )

    def _ended(
        self,
        url: str,
        target: ScanTarget,
        reason: ScanErrorReason | None,
        *,
        outcome: str | None = None,
        message: str | None = None,
        status: int | None = None,
        final_url: str | None = None,
        page: PageFacts | None = None,
    ) -> ScanResult:
        if outcome is None:
            outcome = "refused" if reason in REFUSED_REASONS else "failed"
        return ScanResult(
            outcome=outcome,  # type: ignore[arg-type]
            reason=reason,
            message=message if message is not None else message_for(reason, status=status) if reason else "",
            requested_url=url,
            final_url=final_url,
            target=target,
            scanned_at=self._now(),
            page=page,
            summary=None,
            criteria=(),
            best_practices=(),
            engine=EngineInfo.of(self.axe.manifest),
        )

    def _now(self) -> datetime:
        return datetime.fromtimestamp(self.clock(), UTC).replace(microsecond=0)
