"""T027, S-06: real scans of every fixture page through the in-memory MCP client (SC-001).

Each documented failure appears under its criterion with its element, and nothing undocumented is reported as a
failure. The scanner uses the test address policy so it can reach the local fixture server.
Needs the Chromium headless shell: `uv run playwright install --only-shell chromium`.
"""

import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
from fastmcp import Client
from fastmcp.client.transports import FastMCPTransport

from a11y_audit.domain.scan.address import LOOPBACK_ALLOWED
from a11y_audit.domain.scan.mapping import load_axe
from a11y_audit.domain.scan.scanner import Scanner
from a11y_audit.domain.wcag_data import load_wcag
from a11y_audit.server.app import create_app
from scan_site import PAGE_NAMES, PAGES, fixture_site

pytestmark = [pytest.mark.scan, pytest.mark.anyio]

McpClient = Client[FastMCPTransport]


@pytest.fixture(scope="module")
def site() -> Iterator[str]:
    with fixture_site() as url:
        yield url


@pytest.fixture
async def client() -> AsyncIterator[McpClient]:
    scanner = Scanner(axe=load_axe(load_wcag()[1]), policy=LOOPBACK_ALLOWED)
    async with Client(create_app(scanner=scanner)) as c:
        yield c


def pairs(result: dict[str, Any], outcome: str, determination: str) -> set[tuple[str, str]]:
    return {
        (c["number"], f["rule_id"])
        for c in result["criteria"]
        if c["outcome"] == outcome
        for f in c["findings"]
        if f["determination"] == determination
    }


@pytest.mark.parametrize("name", PAGE_NAMES)
async def test_s06_fixture_page(client: McpClient, site: str, name: str) -> None:
    expected = json.loads((PAGES / name / "expected.json").read_text(encoding="utf-8"))
    call = await client.call_tool("scan_page", {"url": f"{site}/{name}/index.html"})
    result: dict[str, Any] = call.structured_content  # pyright: ignore[reportAssignmentType]
    assert result["outcome"] == "completed", result["message"]

    failed = pairs(result, "failed", "automated")
    documented = {(f["criterion"], f["rule"]) for f in expected["failures"]}
    assert failed == documented, f"{name}: reported {sorted(failed)}, documented {sorted(documented)}"

    review = {(c["number"], f["rule_id"]) for c in result["criteria"] for f in c["findings"]
              if f["determination"] != "automated"}  # fmt: skip
    for item in expected["needs_review"]:
        assert (item["criterion"], item["rule"]) in review, name

    best = {b["rule_id"] for b in result["best_practices"]}
    assert set(expected["best_practice"]) <= best, name

    # Every failing element is located and quoted.
    for c in result["criteria"]:
        for f in c["findings"]:
            assert f["locator"] and f["html_excerpt"].startswith("<"), f
    assert result["page"]["unscanned_frames"] == expected["unscanned_frames"]
    summary = result["summary"]
    assert summary["failed_criteria"] == len({c for c, _ in documented})
    if not documented:
        assert summary["failures"] == 0
        assert "No automated failures doesn't mean the page meets WCAG." in summary["text"]
