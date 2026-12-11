"""SN-01, SN-02: the lookup page's copies of the tool's contract stay equal to the tool (feature 003; FR-014).

The page reads `get_criterion` output through a committed snapshot of its output schema, and checks the input
limits in the browser with the tool's own wording. These tests fail when either drifts from the live tool.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client
from fastmcp.client.transports import FastMCPTransport

pytestmark = pytest.mark.anyio

LOOKUP_DIR = Path(__file__).resolve().parents[2] / "web" / "src" / "lookup"
SCHEMA_SNAPSHOT = LOOKUP_DIR / "get_criterion.schema.json"
MESSAGES = LOOKUP_DIR / "messages.json"

McpClient = Client[FastMCPTransport]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


async def error_text(client: McpClient, query: str) -> str:
    result = await client.call_tool("get_criterion", {"query": query}, raise_on_error=False)
    assert result.is_error
    assert result.structured_content is None
    return "".join(getattr(block, "text", "") for block in result.content)


async def test_sn01_schema_snapshot(client: McpClient) -> None:
    tool = (await client.list_tools())[0]
    assert tool.name == "get_criterion"
    assert read_json(SCHEMA_SNAPSHOT) == tool.output_schema, (
        "web/src/lookup/get_criterion.schema.json differs from the tool's output schema. "
        "Update the snapshot and the page's types (web/src/lookup/types.ts) together."
    )


async def test_sn02_input_error_wording(client: McpClient) -> None:
    messages = read_json(MESSAGES)
    assert set(messages) == {"empty", "tooLong", "maxLength"}
    assert messages["empty"] == await error_text(client, "")
    assert messages["empty"] == await error_text(client, "   ")
    assert messages["tooLong"] == await error_text(client, "x" * (messages["maxLength"] + 1))
