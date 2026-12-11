"""The `scan_page` MCP tool (specs/004-wcag-url-scan/contracts/scan_page.md). A thin wrapper over the scanner."""

import json
import logging
from typing import Annotated, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_request
from fastmcp.tools import ToolResult
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from a11y_audit.domain.models import DataSource, InputError
from a11y_audit.domain.scan.address import MAX_URL_CHARS, ScanTarget
from a11y_audit.domain.scan.browser import PageFacts
from a11y_audit.domain.scan.results import (
    BestPracticeResult,
    CriterionResult,
    Finding,
    ScanResult,
    Summary,
)
from a11y_audit.domain.scan.scanner import Scanner
from a11y_audit.server.criterion_tool import InvalidQueryError, SourceOut
from a11y_audit.server.render import STANDARD

logger = logging.getLogger(__name__)

TOOL_NAME = "scan_page"
DESCRIPTION = (
    "Scan one public web page against WCAG with automated checks (axe-core in a browser). Returns failures grouped "
    "by success criterion with the failing elements, items that need human review, criteria the checks don't "
    "cover, and failed best-practice checks that aren't WCAG requirements. Automated checks find only some "
    "problems: results never mean the page meets WCAG. Private and internal addresses are refused. Limited to 10 "
    "scans a minute and 100 a day for everyone."
)
SERVER_ERROR_MESSAGE = "The scan failed because of a server error. Try again."
URL_DESCRIPTION = (
    f"Address of the page to scan, such as https://example.com. 1 to {MAX_URL_CHARS:,} characters after trimming; "
    "https:// is added when there is no scheme."
)
REQUEST_CONTEXT_HEADER = "x-amzn-request-context"

WcagVersionIn = Literal["2.0", "2.1", "2.2"]
LevelIn = Literal["A", "AA"]


class TargetOut(BaseModel):
    wcag_version: WcagVersionIn
    level: LevelIn


class PageOut(BaseModel):
    http_status: int
    title: str
    loaded_fully: bool
    unscanned_frames: int
    bytes_loaded: int

    @classmethod
    def of(cls, page: PageFacts) -> "PageOut":
        return cls(
            http_status=page.http_status,
            title=page.title,
            loaded_fully=page.loaded_fully,
            unscanned_frames=page.unscanned_frames,
            bytes_loaded=page.bytes_loaded,
        )


class SummaryOut(BaseModel):
    failures: int
    failed_criteria: int
    needs_review_items: int
    needs_review_criteria: int
    best_practice_failures: int
    no_automated_failures_criteria: int
    not_tested_criteria: int
    obsolete_criteria: int
    text: str

    @classmethod
    def of(cls, s: Summary) -> "SummaryOut":
        return cls(
            failures=s.failures,
            failed_criteria=s.failed_criteria,
            needs_review_items=s.needs_review_items,
            needs_review_criteria=s.needs_review_criteria,
            best_practice_failures=s.best_practice_failures,
            no_automated_failures_criteria=s.no_automated_failures_criteria,
            not_tested_criteria=s.not_tested_criteria,
            obsolete_criteria=s.obsolete_criteria,
            text=s.text,
        )


class FindingOut(BaseModel):
    rule_id: str
    determination: Literal["automated", "partially automated, needs human review"]
    impact: Literal["minor", "moderate", "serious", "critical"] | None
    locator: str
    html_excerpt: str
    what_was_wrong: str
    help: str
    help_url: str

    @classmethod
    def of(cls, f: Finding) -> "FindingOut":
        impact = f.impact if f.impact in ("minor", "moderate", "serious", "critical") else None
        return cls(
            rule_id=f.rule_id,
            determination=f.determination,
            impact=impact,  # pyright: ignore[reportArgumentType]
            locator=f.locator,
            html_excerpt=f.html_excerpt,
            what_was_wrong=f.what_was_wrong,
            help=f.help,
            help_url=f.help_url,
        )


class CriterionOut(BaseModel):
    number: str
    name: str
    level: Literal["A", "AA", "AAA"] | None
    understanding_url: str
    outcome: Literal["failed", "needs_review", "no_automated_failures", "not_tested", "obsolete"]
    rules: list[str]
    findings_total: int
    findings: list[FindingOut]

    @classmethod
    def of(cls, c: CriterionResult) -> "CriterionOut":
        return cls(
            number=c.number,
            name=c.name,
            level=c.level,
            understanding_url=c.understanding_url,
            outcome=c.outcome,
            rules=list(c.rules),
            findings_total=c.findings_total,
            findings=[FindingOut.of(f) for f in c.findings],
        )


class BestPracticeOut(BaseModel):
    rule_id: str
    help: str
    description: str
    help_url: str
    findings_total: int
    findings: list[FindingOut]

    @classmethod
    def of(cls, b: BestPracticeResult) -> "BestPracticeOut":
        return cls(
            rule_id=b.rule_id,
            help=b.help,
            description=b.description,
            help_url=b.help_url,
            findings_total=b.findings_total,
            findings=[FindingOut.of(f) for f in b.findings],
        )


class EngineOut(BaseModel):
    name: Literal["axe-core"]
    version: str
    license: str
    url: str


class ScanOut(BaseModel):
    outcome: Literal["completed", "refused", "failed", "busy"]
    reason: (
        Literal[
            "invalid_address",
            "address_not_allowed",
            "unreachable",
            "error_status",
            "not_html",
            "too_large",
            "too_many_redirects",
            "timed_out",
            "engine_error",
            "limit_unavailable",
        ]
        | None
    )
    message: str
    requested_url: str
    final_url: str | None
    target: TargetOut
    scanned_at: str
    page: PageOut | None
    summary: SummaryOut | None
    criteria: list[CriterionOut]
    best_practices: list[BestPracticeOut]
    engine: EngineOut
    source: SourceOut

    @classmethod
    def of(cls, r: ScanResult, source: DataSource) -> "ScanOut":
        return cls(
            outcome=r.outcome,
            reason=r.reason,
            message=r.message,
            requested_url=r.requested_url,
            final_url=r.final_url,
            target=TargetOut(wcag_version=r.target.wcag_version, level=r.target.level),
            scanned_at=r.scanned_at.isoformat().replace("+00:00", "Z"),
            page=PageOut.of(r.page) if r.page else None,
            summary=SummaryOut.of(r.summary) if r.summary else None,
            criteria=[CriterionOut.of(c) for c in r.criteria],
            best_practices=[BestPracticeOut.of(b) for b in r.best_practices],
            engine=EngineOut(name="axe-core", version=r.engine.version, license=r.engine.license, url=r.engine.url),
            source=SourceOut.of(source),
        )


# --- Text content (contracts/scan_page.md: the same result, with headings, labels in words) ---------------------

SECTIONS: tuple[tuple[str, str], ...] = (
    ("failed", "Failures"),
    ("needs_review", "Needs human review"),
    ("no_automated_failures", "No automated failures found"),
    ("not_tested", "Not tested automatically"),
    ("obsolete", "Obsolete"),
)
BEST_PRACTICES_HEADING = "Best practices (not WCAG requirements)"


def _finding_lines(f: FindingOut) -> list[str]:
    impact = f"impact {f.impact}" if f.impact else "impact not given"
    lines = [
        f"- {f.help} (rule {f.rule_id}). Determination: {f.determination}; {impact}.",
        f"  Element: `{f.locator}`",
        f"  Markup: `{f.html_excerpt}`" if "`" not in f.html_excerpt else f"  Markup: ``{f.html_excerpt}``",
    ]
    if f.what_was_wrong:
        lines.append("  What was wrong: " + f.what_was_wrong.replace("\n", " ").replace("  ", " "))
    lines.append(f"  More: {f.help_url}")
    return lines


def _more(shown: int, total: int) -> list[str]:
    return [f"- And {total - shown} more not listed."] if total > shown else []


def render_scan(out: ScanOut) -> str:
    target = f"WCAG {out.target.wcag_version}, level {'A' if out.target.level == 'A' else 'A and AA'}"
    lines = [f"# Scan of {out.requested_url}", "", f"Target: {target}.", f"Result: {out.outcome}."]
    if out.reason:
        lines.append(f"Reason: {out.reason.replace('_', ' ')}.")
    lines += ["", out.message]
    if out.final_url and out.final_url != out.requested_url:
        lines += ["", f"Scanned address after redirects: {out.final_url}"]
    if out.outcome == "completed":
        for outcome, heading in SECTIONS:
            group = [c for c in out.criteria if c.outcome == outcome]
            if not group:
                continue
            lines += ["", f"## {heading} ({len(group)})"]
            for c in group:
                level = f"level {c.level}" if c.level else "no level"
                if outcome in ("failed", "needs_review"):
                    lines += ["", f"### {c.number} {c.name} ({level})", f"Understanding: {c.understanding_url}"]
                    for f in c.findings:
                        lines += _finding_lines(f)
                    lines += _more(len(c.findings), c.findings_total)
                else:
                    lines.append(f"- {c.number} {c.name} ({level}): {c.understanding_url}")
        if out.best_practices:
            lines += ["", f"## {BEST_PRACTICES_HEADING} ({len(out.best_practices)})"]
            for b in out.best_practices:
                lines += ["", f"### {b.help} (rule {b.rule_id})", b.description]
                for f in b.findings:
                    lines += _finding_lines(f)
                lines += _more(len(b.findings), b.findings_total)
    lines += [
        "",
        "---",
        f"Checked with {out.engine.name} {out.engine.version} ({out.engine.license}), {out.engine.url}. "
        "Automated checks find only some problems.",
        f"Criteria: {STANDARD} {out.source.wcag_version}, {out.source.source_url}.",
    ]
    return "\n".join(lines) + "\n"


def request_arrival() -> float | None:
    """When API Gateway received the request (seconds), from the Lambda Web Adapter's request-context header, so
    a cold start comes out of the scan's budget (research R1). None when not behind API Gateway."""
    try:
        request = get_http_request()
    except RuntimeError:
        return None
    raw = request.headers.get(REQUEST_CONTEXT_HEADER)
    if not raw:
        return None
    try:
        epoch_ms = json.loads(raw).get("timeEpoch")
        return float(epoch_ms) / 1000 if epoch_ms else None
    except (ValueError, TypeError, AttributeError):
        return None


def register_scan_tool(app: FastMCP, scanner: Scanner, source: DataSource) -> None:
    @app.tool(
        name=TOOL_NAME,
        description=DESCRIPTION,
        output_schema=ScanOut.model_json_schema(),
        annotations=ToolAnnotations(read_only_hint=True, idempotent_hint=False, open_world_hint=True),
    )
    async def scan_page(  # pyright: ignore[reportUnusedFunction]
        url: Annotated[str, Field(description=URL_DESCRIPTION)],
        wcag_version: Annotated[WcagVersionIn, Field(description="WCAG version to check against")] = "2.2",
        level: Annotated[LevelIn, Field(description='"A", or "AA" for levels A and AA')] = "AA",
    ) -> ToolResult:
        try:
            result = await scanner.scan(url, ScanTarget(wcag_version, level), arrived_at=request_arrival())
        except InputError as exc:
            raise InvalidQueryError(str(exc)) from exc
        except Exception as exc:
            logger.exception("scan_page failed", extra={"fields": {"event": "tool_failure", "tool": TOOL_NAME}})
            raise ToolError(SERVER_ERROR_MESSAGE) from exc
        out = ScanOut.of(result, source)
        return ToolResult(content=render_scan(out), structured_content=out.model_dump(mode="json"))
