"""C-01 to C-12: `get_criterion` contract through the in-memory MCP client (contracts/get_criterion.md)."""

import json
import re
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from fastmcp import Client
from fastmcp.client.transports import FastMCPTransport

from a11y_audit.domain.lookup import CriterionIndex
from a11y_audit.domain.wcag_data import load_wcag
from a11y_audit.server.render import render

pytestmark = pytest.mark.anyio

CONTRACT = (
    Path(__file__).resolve().parents[2] / "specs" / "001-wcag-criterion-lookup" / "contracts" / "get_criterion.md"
)
_JSON_BLOCKS = re.findall(r"```json\n(.*?)```", CONTRACT.read_text(encoding="utf-8"), re.S)
CONTRACT_INPUT_SCHEMA: dict[str, Any] = json.loads(_JSON_BLOCKS[0])
CONTRACT_OUTPUT_SCHEMA: dict[str, Any] = json.loads(_JSON_BLOCKS[1])
CONTRACT_DESCRIPTION = re.search(r'\*\*Description shown to agents\*\*: "(.*?)"', CONTRACT.read_text(), re.S)

SOURCE, CRITERIA = load_wcag()
INDEX = CriterionIndex(SOURCE, CRITERIA)

McpClient = Client[FastMCPTransport]


async def call(client: McpClient, query: str) -> Any:
    return await client.call_tool("get_criterion", {"query": query}, raise_on_error=False)


async def structured(client: McpClient, query: str) -> dict[str, Any]:
    result = await call(client, query)
    assert not result.is_error, result.content
    assert isinstance(result.structured_content, dict)
    return result.structured_content  # pyright: ignore[reportUnknownVariableType]


# --- User Story 1 ---------------------------------------------------------------------------------


async def test_c01_tool_listing(client: McpClient) -> None:
    tools = await client.list_tools()
    assert [t.name for t in tools] == ["get_criterion", "scan_page"]  # scan_page: feature 004
    tool = tools[0]
    assert CONTRACT_DESCRIPTION is not None
    assert tool.description == " ".join(CONTRACT_DESCRIPTION.group(1).split())
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.idempotent_hint is True
    assert tool.annotations.open_world_hint is False


async def test_c02_input_schema(client: McpClient) -> None:
    tool = (await client.list_tools())[0]
    assert tool.input_schema == CONTRACT_INPUT_SCHEMA


async def test_c03_output_schema(client: McpClient) -> None:
    tool = (await client.list_tools())[0]
    schema = tool.output_schema
    assert schema is not None
    assert schema["type"] == "object"
    assert sorted(schema["required"]) == sorted(CONTRACT_OUTPUT_SCHEMA["required"])
    assert sorted(schema["properties"]) == sorted(CONTRACT_OUTPUT_SCHEMA["properties"])
    assert schema["properties"]["outcome"]["enum"] == CONTRACT_OUTPUT_SCHEMA["properties"]["outcome"]["enum"]


@pytest.mark.parametrize("number", [sc.number for sc in CRITERIA])
async def test_c04_found_for_every_number(client: McpClient, number: str) -> None:
    data = await structured(client, number)
    tool = (await client.list_tools())[0]
    assert tool.output_schema is not None
    jsonschema.validate(data, tool.output_schema)
    jsonschema.validate(data, CONTRACT_OUTPUT_SCHEMA)
    assert data["outcome"] == "found"
    expected = INDEX.lookup(number).criterion
    assert expected is not None
    criterion = data["criterion"]
    assert criterion["number"] == expected.number
    assert criterion["text"] == expected.text
    assert criterion["notes"] == list(expected.notes)
    assert criterion["defined_terms"] == [{"term": t.term, "url": t.url} for t in expected.defined_terms]
    assert criterion["versions"] == list(expected.versions)
    assert criterion["level"] == expected.level
    assert criterion["status"] == expected.status
    assert criterion["understanding_url"] == expected.understanding_url


@pytest.mark.parametrize("query", ["1.4.1", "1.1.1", "4.1.1"])
async def test_c06_text_matches_structured_result(client: McpClient, query: str) -> None:
    result = await call(client, query)
    assert len(result.content) == 1
    assert result.content[0].text == render(INDEX.lookup(query))


async def test_c07_source_on_every_result(client: McpClient) -> None:
    source = (await structured(client, "1.4.3"))["source"]
    assert source == {
        "standard": "Web Content Accessibility Guidelines (WCAG)",
        "wcag_version": "2.2",
        "source_url": "https://www.w3.org/WAI/WCAG22/wcag.json",
        "retrieved": "2026-12-09",
        "license_url": SOURCE.license_url,
    }


async def test_c08_query_echoed_before_trimming(client: McpClient) -> None:
    assert (await structured(client, " SC 1.4.3 "))["query"] == " SC 1.4.3 "


@pytest.mark.parametrize(
    "arguments", [{}, {"query": 5}, {"query": "1.4.3", "extra": True}], ids=["missing", "wrong-type", "extra-field"]
)
async def test_c09_schema_rejections(client: McpClient, arguments: dict[str, Any]) -> None:
    result = await client.call_tool("get_criterion", arguments, raise_on_error=False)
    assert result.is_error
    assert result.structured_content is None


# --- User Story 2 ---------------------------------------------------------------------------------


def check_invariants(data: dict[str, Any]) -> None:
    """The four rules in the contract that always hold."""
    jsonschema.validate(data, CONTRACT_OUTPUT_SCHEMA)
    if data["outcome"] == "found":
        assert isinstance(data["criterion"], dict)
        assert data["matches"] == []
    elif data["outcome"] == "multiple_matches":
        assert data["criterion"] is None
        assert len(data["matches"]) >= 2
        numbers = [tuple(int(p) for p in m["number"].split(".")) for m in data["matches"]]
        assert numbers == sorted(numbers)
    else:
        assert data["outcome"] == "not_found"
        assert data["criterion"] is None
        assert data["matches"] == []
    if data["criterion"] is not None:
        assert (data["criterion"]["status"] == "obsolete") == (data["criterion"]["level"] is None)


@pytest.mark.parametrize("query", ["focus visible", "contrast", "non-text-content", "keyboard"])
async def test_c05_invariants_found_and_multiple(client: McpClient, query: str) -> None:
    check_invariants(await structured(client, query))


async def test_c05_contrast_is_multiple_matches(client: McpClient) -> None:
    data = await structured(client, "contrast")
    assert data["outcome"] == "multiple_matches"
    assert [m["number"] for m in data["matches"]] == ["1.4.3", "1.4.6", "1.4.11"]


# --- User Story 3 ---------------------------------------------------------------------------------

EMPTY_MESSAGE = "Enter a success criterion number such as 1.4.3, or a name such as Contrast (Minimum)."
TOO_LONG_MESSAGE = (
    "The query is too long. Enter at most 200 characters, such as a number like 1.4.3 or a name like "
    "Contrast (Minimum)."
)
SERVER_ERROR_MESSAGE = "The lookup failed because of a server error. Try again."


@pytest.mark.parametrize("query", ["9.9.9", "1.4", "no such thing", "4.1.1"])
async def test_c05_invariants_not_found_and_obsolete(client: McpClient, query: str) -> None:
    check_invariants(await structured(client, query))


@pytest.mark.parametrize("query, message", [("", EMPTY_MESSAGE), ("   ", EMPTY_MESSAGE), ("x" * 201, TOO_LONG_MESSAGE)])
async def test_c10_invalid_query_is_a_tool_error(client: McpClient, query: str, message: str) -> None:
    result = await call(client, query)
    assert result.is_error
    assert result.structured_content is None
    assert result.content[0].text == message


async def test_c11_internal_failure_is_generic(
    client: McpClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def boom(self: CriterionIndex, query: str) -> None:
        raise RuntimeError("index exploded: internal detail")

    monkeypatch.setattr(CriterionIndex, "lookup", boom)
    with caplog.at_level("INFO"):
        result = await call(client, "1.4.3")
    assert result.is_error
    assert result.content[0].text == SERVER_ERROR_MESSAGE
    assert "internal detail" not in result.content[0].text
    assert "internal detail" in caplog.text


# --- Polish: quickstart demo scenarios (C-12) -----------------------------------------------------

QUICKSTART = [
    ("1.4.3", "found", "1.4.3"),
    ("focus visible", "found", "2.4.7"),
    ("1.4.1", "found", "1.4.1"),
    ("1.1.1", "found", "1.1.1"),
    ("2.4.11", "found", "2.4.11"),
    ("contrast", "multiple_matches", None),
    ("4.1.1", "found", "4.1.1"),
    ("9.9.9", "not_found", None),
    ("1.4", "not_found", None),
]


@pytest.mark.parametrize("query, outcome, number", QUICKSTART, ids=[q for q, _, _ in QUICKSTART])
async def test_c12_quickstart_scenarios(client: McpClient, query: str, outcome: str, number: str | None) -> None:
    data = await structured(client, query)
    check_invariants(data)
    assert data["outcome"] == outcome
    criterion: dict[str, Any] = data["criterion"] or {}
    assert data["source"]["wcag_version"] == "2.2"
    if number:
        assert criterion["number"] == number
        assert criterion["understanding_url"].startswith("https://www.w3.org/WAI/WCAG22/Understanding/")
    if query == "1.4.3":
        assert criterion["level"] == "AA"
        assert [line.split(":")[0] for line in criterion["text"].split("\n") if line.startswith("- ")] == [
            "- Large Text",
            "- Incidental",
            "- Logotypes",
        ]
    if query == "focus visible":
        assert data["criterion"] == (await structured(client, "2.4.7"))["criterion"]
    if query == "1.4.1":
        assert len(criterion["notes"]) == 1
    if query == "1.1.1":
        assert [t["term"] for t in criterion["defined_terms"][:2]] == ["non-text content", "text alternative"]
    if query == "2.4.11":
        assert criterion["versions"] == ["2.2"]
    if query == "contrast":
        assert [m["number"] for m in data["matches"]] == ["1.4.3", "1.4.6", "1.4.11"]
    if query == "4.1.1":
        assert (criterion["status"], criterion["level"], criterion["versions"]) == ("obsolete", None, ["2.0", "2.1"])
    if query in ("9.9.9", "1.4"):
        assert f'"{query}"' in data["message"]
    if query == "1.4":
        assert "Only success criteria can be looked up" in data["message"]


async def test_c12_scenario_10_whitespace_is_a_tool_error(client: McpClient) -> None:
    result = await call(client, "   ")
    assert result.is_error
    assert result.content[0].text == EMPTY_MESSAGE
