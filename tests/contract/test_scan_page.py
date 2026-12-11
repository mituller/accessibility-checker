"""S-01 to S-05 and S-07: `scan_page` through the in-memory MCP client (specs/004-wcag-url-scan/contracts/scan_page.md).

The browser, resolver, limiter and clock are fakes injected through `create_app`; S-06 (real scans) is in
tests/integration/test_scan_accuracy.py.
"""

import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from fastmcp import Client
from fastmcp.client.transports import FastMCPTransport

from a11y_audit.domain.scan.browser import PageFacts, PageScan, ScanFailure
from a11y_audit.domain.scan.limiter import Admission, LimitUnavailable, MemoryLimiter
from a11y_audit.domain.scan.mapping import load_axe
from a11y_audit.domain.scan.messages import BUSY_MESSAGE, DAILY_LIMIT_MESSAGE, message_for
from a11y_audit.domain.scan.scanner import Scanner
from a11y_audit.domain.wcag_data import load_wcag
from a11y_audit.server.app import create_app

pytestmark = pytest.mark.anyio

CONTRACT = Path(__file__).resolve().parents[2] / "specs" / "004-wcag-url-scan" / "contracts" / "scan_page.md"
CONTRACT_TEXT = CONTRACT.read_text(encoding="utf-8")
CONTRACT_DESCRIPTION = " ".join(re.search(r'## Description \(as sent to clients\)\n\n"(.*?)"', CONTRACT_TEXT, re.S)
                                .group(1).split())  # type: ignore[union-attr]  # fmt: skip
OUTPUT_FIELDS = re.findall(r"^(\w+) {2,}", CONTRACT_TEXT.split("## Output (`structuredContent`)")[1].split("```")[1],
                           re.M)  # fmt: skip
TOP_LEVEL = [f for f in OUTPUT_FIELDS if f != "finding"]

_, CRITERIA = load_wcag()
AXE = load_axe(CRITERIA)
PUBLIC_IP = "93.184.215.14"
FORBIDDEN_WORDS = ("passes", "passed", "conform", "complian")

McpClient = Client[FastMCPTransport]


def node(n: int, html: str = "<img src=a.png>") -> dict[str, Any]:
    return {"html": html, "target": [f"#e{n}"], "failureSummary": "Fix any of the following:\n  no alt"}


class FakeBrowser:
    def __init__(self) -> None:
        self.next: PageScan | Exception | None = None
        self.calls = 0

    async def __call__(self, url: str, **kw: Any) -> PageScan:
        self.calls += 1
        if isinstance(self.next, Exception):
            raise self.next
        if self.next is not None:
            return self.next
        raw = {
            "violations": [
                {"id": "image-alt", "impact": "critical", "nodes": [node(n) for n in range(25)]},
                {"id": "region", "impact": "moderate", "nodes": [node(99, "<p>loose</p>")]},
            ],
            "incomplete": [{"id": "color-contrast", "impact": "serious", "nodes": [node(50, "<p>x" * 200)]}],
            "passes": [r for r in kw["rules"] if r not in {"image-alt", "region", "color-contrast"}],
            "inapplicable": [],
        }
        return PageScan(final_url=url, facts=PageFacts(200, "Home page", True, 1, 4321), axe=raw)


async def resolve(host: str, port: int) -> list[str]:
    if host == "nowhere.example":
        raise OSError("not found")
    return ["10.1.1.1"] if host == "intranet.example" else [PUBLIC_IP]


class Limiter(MemoryLimiter):
    down = False

    def try_start(self, now: float) -> Admission:
        if self.down:
            raise LimitUnavailable("down")
        return super().try_start(now)


@pytest.fixture
def browser() -> FakeBrowser:
    return FakeBrowser()


@pytest.fixture
def limiter() -> Limiter:
    return Limiter()


@pytest.fixture
async def client(browser: FakeBrowser, limiter: Limiter) -> AsyncIterator[McpClient]:
    scanner = Scanner(axe=AXE, limiter=limiter, resolver=resolve, browse=browser)
    async with Client(create_app(scanner=scanner)) as c:
        yield c


async def scan(client: McpClient, url: str = "example.com", **args: Any) -> dict[str, Any]:
    result = await client.call_tool("scan_page", {"url": url, **args}, raise_on_error=False)
    assert not result.is_error, result.content
    assert isinstance(result.structured_content, dict)
    return result.structured_content  # pyright: ignore[reportUnknownVariableType]


async def scan_tool(client: McpClient) -> Any:
    return next(t for t in await client.list_tools() if t.name == "scan_page")


# --- S-01: schemas and defaults ----------------------------------------------------------------------------------


async def test_s01_description_and_annotations(client: McpClient) -> None:
    tool = await scan_tool(client)
    assert tool.description == CONTRACT_DESCRIPTION
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.open_world_hint is True
    assert tool.annotations.idempotent_hint is False


async def test_s01_input_schema(client: McpClient) -> None:
    schema = (await scan_tool(client)).input_schema
    assert schema["required"] == ["url"]
    props = schema["properties"]
    assert set(props) == {"url", "wcag_version", "level"}
    assert props["wcag_version"]["enum"] == ["2.0", "2.1", "2.2"] and props["wcag_version"]["default"] == "2.2"
    assert props["level"]["enum"] == ["A", "AA"] and props["level"]["default"] == "AA"


async def test_s01_output_schema_matches_contract(client: McpClient) -> None:
    schema = (await scan_tool(client)).output_schema
    assert set(schema["properties"]) == set(TOP_LEVEL)
    assert set(schema["required"]) == set(schema["properties"])
    result = await scan(client)
    jsonschema.validate(result, schema)


async def test_s01_defaults(client: McpClient) -> None:
    result = await scan(client)
    assert result["target"] == {"wcag_version": "2.2", "level": "AA"}
    assert result["requested_url"] == "https://example.com/"
    assert result["engine"]["name"] == "axe-core" and result["engine"]["version"] == "4.14.1"
    assert result["source"]["wcag_version"] == "2.2"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", result["scanned_at"])


@pytest.mark.parametrize("url", ["", "   ", "x" * 2001])
async def test_s01_empty_or_long_url_is_tool_error(client: McpClient, browser: FakeBrowser, url: str) -> None:
    result = await client.call_tool("scan_page", {"url": url}, raise_on_error=False)
    assert result.is_error
    assert browser.calls == 0


@pytest.mark.parametrize(("args", "field"), [({"wcag_version": "3.0"}, "wcag_version"), ({"level": "AAA"}, "level")])
async def test_s01_invalid_target_is_tool_error(client: McpClient, args: dict[str, str], field: str) -> None:
    result = await client.call_tool("scan_page", {"url": "example.com", **args}, raise_on_error=False)
    assert result.is_error


# --- S-02: every outcome and reason ------------------------------------------------------------------------------


async def test_s02_completed(client: McpClient) -> None:
    result = await scan(client)
    assert (result["outcome"], result["reason"]) == ("completed", None)
    assert result["page"] == {"http_status": 200, "title": "Home page", "loaded_fully": True, "unscanned_frames": 1,
                              "bytes_loaded": 4321}  # fmt: skip
    assert result["message"].startswith(result["summary"]["text"])
    assert result["message"].endswith("1 frame from another site wasn't scanned.")


@pytest.mark.parametrize(
    ("url", "outcome", "reason"),
    [
        ("ftp://example.com/", "refused", "invalid_address"),
        ("http://intranet.example/", "refused", "address_not_allowed"),
        ("http://169.254.169.254/", "refused", "address_not_allowed"),
        ("https://nowhere.example/", "failed", "unreachable"),
    ],
)
async def test_s02_address_outcomes(
    client: McpClient, browser: FakeBrowser, url: str, outcome: str, reason: str
) -> None:
    result = await scan(client, url)
    assert (result["outcome"], result["reason"]) == (outcome, reason)
    assert result["message"] == message_for(reason)  # type: ignore[arg-type]
    assert result["criteria"] == [] and result["summary"] is None and result["page"] is None
    assert browser.calls == 0


@pytest.mark.parametrize(
    "failure",
    [
        ScanFailure("unreachable"),
        ScanFailure("error_status", status=500),
        ScanFailure("not_html"),
        ScanFailure("too_large"),
        ScanFailure("too_many_redirects"),
        ScanFailure("timed_out"),
        ScanFailure("engine_error"),
        ScanFailure("address_not_allowed", final_url="http://10.0.0.1/"),
    ],
)
async def test_s02_browser_outcomes(client: McpClient, browser: FakeBrowser, failure: ScanFailure) -> None:
    browser.next = failure
    result = await scan(client)
    assert result["reason"] == failure.reason
    assert result["outcome"] == ("refused" if failure.reason == "address_not_allowed" else "failed")
    assert result["message"] == message_for(failure.reason, status=failure.status)
    if failure.status:
        assert result["page"]["http_status"] == failure.status


async def test_s02_busy(client: McpClient) -> None:
    for _ in range(10):
        assert (await scan(client))["outcome"] == "completed"
    result = await scan(client)
    assert (result["outcome"], result["reason"], result["message"]) == ("busy", None, BUSY_MESSAGE)


async def test_s02_daily_limit(client: McpClient, limiter: Limiter) -> None:
    limiter.per_day = 1
    assert (await scan(client))["outcome"] == "completed"
    result = await scan(client)
    assert (result["outcome"], result["reason"], result["message"]) == ("busy", None, DAILY_LIMIT_MESSAGE)
    assert result["criteria"] == [] and result["summary"] is None


async def test_s02_limit_unavailable(client: McpClient, limiter: Limiter) -> None:
    limiter.down = True
    result = await scan(client)
    assert (result["outcome"], result["reason"]) == ("failed", "limit_unavailable")


async def test_s02_crash_is_engine_error(client: McpClient, browser: FakeBrowser) -> None:
    browser.next = RuntimeError("chromium died")
    result = await scan(client)
    assert (result["outcome"], result["reason"]) == ("failed", "engine_error")


# --- S-03: each criterion once -----------------------------------------------------------------------------------


@pytest.mark.parametrize(("version", "level"), [("2.0", "A"), ("2.1", "AA"), ("2.2", "AA")])
async def test_s03_each_criterion_once(client: McpClient, version: str, level: str) -> None:
    result = await scan(client, wcag_version=version, level=level)
    numbers = [c["number"] for c in result["criteria"]]
    assert len(numbers) == len(set(numbers))
    levels = {"A"} if level == "A" else {"A", "AA"}
    expected = {
        sc.number for sc in CRITERIA if version in sc.versions and (sc.level in levels or sc.status == "obsolete")
    }
    assert set(numbers) == expected
    parsing = [c for c in result["criteria"] if c["number"] == "4.1.1"]
    if version == "2.2":
        assert parsing == []
    else:
        assert parsing[0]["outcome"] == "obsolete" and parsing[0]["findings"] == []


# --- S-04: caps --------------------------------------------------------------------------------------------------


async def test_s04_findings_capped_and_excerpts_cut(client: McpClient) -> None:
    result = await scan(client)
    alt = next(c for c in result["criteria"] if c["number"] == "1.1.1")
    assert alt["outcome"] == "failed"
    assert len(alt["findings"]) == 20 and alt["findings_total"] == 25
    contrast = next(c for c in result["criteria"] if c["number"] == "1.4.3")
    assert contrast["outcome"] == "needs_review"
    excerpt = contrast["findings"][0]["html_excerpt"]
    assert len(excerpt) == 300 and excerpt.endswith("…")


# --- S-05: best practices kept apart -----------------------------------------------------------------------------


async def test_s05_best_practices_apart(client: McpClient) -> None:
    result = await scan(client)
    assert [b["rule_id"] for b in result["best_practices"]] == ["region"]
    assert result["summary"]["best_practice_failures"] == 1
    assert result["summary"]["failures"] == 25
    assert all(f["rule_id"] != "region" for c in result["criteria"] for f in c["findings"])


# --- S-07: text content ------------------------------------------------------------------------------------------


async def test_s07_text_content(client: McpClient) -> None:
    result = await client.call_tool("scan_page", {"url": "example.com"})
    text = result.content[0].text  # pyright: ignore[reportAttributeAccessIssue]
    for heading in ("## Failures", "## Needs human review", "## No automated failures found",
                    "## Not tested automatically", "## Best practices (not WCAG requirements)"):  # fmt: skip
        assert heading in text
    assert text.index("## Failures") < text.index("## Needs human review") < text.index("## Not tested")
    assert "Determination: automated" in text
    assert "Determination: partially automated, needs human review" in text
    assert "And 5 more not listed." in text
    assert "impact critical" in text
    lowered = text.lower()
    assert not any(word in lowered for word in FORBIDDEN_WORDS)


async def test_s07_obsolete_section(client: McpClient) -> None:
    result = await client.call_tool("scan_page", {"url": "example.com", "wcag_version": "2.1"})
    text = result.content[0].text  # pyright: ignore[reportAttributeAccessIssue]
    assert "## Obsolete (1)" in text
    assert "4.1.1 Parsing" in text


async def test_s07_failed_text_names_the_reason(client: McpClient, browser: FakeBrowser) -> None:
    browser.next = ScanFailure("not_html")
    result = await client.call_tool("scan_page", {"url": "example.com"})
    text = result.content[0].text  # pyright: ignore[reportAttributeAccessIssue]
    assert "Result: failed." in text
    assert message_for("not_html") in text
    assert "## Failures" not in text
