"""SN-01 to SN-03 (feature 004, T034): the page's copies of the `scan_page` contract stay equal to the tool.

The page reads `scan_page` output through a committed snapshot of its output schema, its tests use results recorded
from the real tool (scripts/record_scan_fixtures.py), and it checks input limits in the browser with the tool's own
wording. These tests fail when any of them drifts from the live tool.
"""

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from fastmcp import Client
from fastmcp.client.transports import FastMCPTransport

from a11y_audit.domain.scan.messages import BUSY_MESSAGE

pytestmark = pytest.mark.anyio

SCAN_DIR = Path(__file__).resolve().parents[2] / "web" / "src" / "scan"
SCHEMA_SNAPSHOT = SCAN_DIR / "scan_page.schema.json"
MESSAGES = SCAN_DIR / "messages.json"
FIXTURES = sorted((SCAN_DIR / "fixtures").glob("*.json"))
REASONS = {
    "invalid_address", "address_not_allowed", "unreachable", "error_status", "not_html", "too_large",
    "too_many_redirects", "timed_out", "engine_error", "limit_unavailable",
}  # fmt: skip

McpClient = Client[FastMCPTransport]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


async def output_schema(client: McpClient) -> dict[str, Any]:
    tool = next(t for t in await client.list_tools() if t.name == "scan_page")
    assert tool.output_schema is not None
    return tool.output_schema


async def error_text(client: McpClient, url: str) -> str:
    result = await client.call_tool("scan_page", {"url": url}, raise_on_error=False)
    assert result.is_error
    return "".join(getattr(block, "text", "") for block in result.content)


async def test_sn01_schema_snapshot(client: McpClient) -> None:
    assert read_json(SCHEMA_SNAPSHOT) == await output_schema(client), (
        "web/src/scan/scan_page.schema.json differs from the tool's output schema. Update the snapshot, "
        "web/src/scan/types.ts and the recorded fixtures (scripts/record_scan_fixtures.py) together."
    )


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
async def test_sn02_recorded_results_match_the_schema(client: McpClient, path: Path) -> None:
    jsonschema.validate(read_json(path), await output_schema(client))


def test_sn02_every_outcome_and_reason_recorded() -> None:
    results = [read_json(p) for p in FIXTURES]
    assert {r["outcome"] for r in results} == {"completed", "refused", "failed", "busy"}
    assert {r["reason"] for r in results if r["reason"]} == REASONS
    completed = [r for r in results if r["outcome"] == "completed"]
    assert any(r["summary"]["failures"] == 0 for r in completed)
    assert any(not r["page"]["loaded_fully"] for r in completed)
    assert any(r["best_practices"] for r in completed)
    assert any(c["outcome"] == "obsolete" for r in completed for c in r["criteria"])


async def test_sn03_input_wording(client: McpClient) -> None:
    messages = read_json(MESSAGES)
    assert set(messages) == {"empty", "tooLong", "maxLength", "busy"}
    assert messages["empty"] == await error_text(client, "")
    assert messages["empty"] == await error_text(client, "   ")
    assert messages["tooLong"] == await error_text(client, "x" * (messages["maxLength"] + 1))
    assert messages["busy"] == BUSY_MESSAGE
