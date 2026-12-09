"""O-01 to O-06: JSON logging and Embedded Metric Format metrics (research R9)."""

import io
import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult

from a11y_audit.server.app import create_app
from a11y_audit.server.observability import JsonFormatter, ToolMetricsMiddleware, configure_logging

SECRET_QUERY = "secret-query-text-1234"


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    """Capture every log record at INFO and above, from every logger, as JSON lines."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        yield stream
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)


def _lines(stream: io.StringIO) -> list[dict[str, Any]]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def _tool_lines(stream: io.StringIO) -> list[dict[str, Any]]:
    return [line for line in _lines(stream) if line.get("event") == "tool_call"]


def _test_app() -> FastMCP:
    app = FastMCP("test")
    app.add_middleware(ToolMetricsMiddleware())

    @app.tool
    def echo(query: str) -> ToolResult:  # pyright: ignore[reportUnusedFunction]
        if query == "fail":
            raise ToolError("failed on purpose")
        return ToolResult(content="ok", structured_content={"outcome": "found"})

    return app


async def _call(app: FastMCP, query: str) -> None:
    async with Client(app) as client:
        await client.call_tool("echo", {"query": query}, raise_on_error=False)


@pytest.mark.anyio
async def test_o01_one_json_line_per_call(log_stream: io.StringIO) -> None:
    await _call(_test_app(), "x")
    lines = _tool_lines(log_stream)
    assert len(lines) == 1
    line = lines[0]
    assert {"request_id", "tool", "outcome", "latency_ms"} <= line.keys()
    assert line["tool"] == "echo"
    assert line["outcome"] == "found"
    assert line["latency_ms"] >= 0


@pytest.mark.anyio
async def test_o02_embedded_metric_format(log_stream: io.StringIO) -> None:
    await _call(_test_app(), "x")
    line = _tool_lines(log_stream)[0]
    directive = line["_aws"]["CloudWatchMetrics"][0]
    assert directive["Namespace"] == "A11yAudit"
    assert directive["Dimensions"] == [["tool"]]
    assert {m["Name"]: m["Unit"] for m in directive["Metrics"]} == {"Latency": "Milliseconds", "Errors": "Count"}
    assert isinstance(line["_aws"]["Timestamp"], int)
    assert line["Latency"] == line["latency_ms"]
    assert line["Errors"] == 0


@pytest.mark.anyio
async def test_o03_error_call_counts_one_error(log_stream: io.StringIO) -> None:
    await _call(_test_app(), "fail")
    line = _tool_lines(log_stream)[0]
    assert line["Errors"] == 1
    assert line["outcome"] == "error"
    assert line["error"] == "ToolError"


@pytest.mark.anyio
@pytest.mark.parametrize("query", [SECRET_QUERY, "fail"])
async def test_o04_query_text_never_logged(log_stream: io.StringIO, query: str) -> None:
    await _call(_test_app(), query if query == "fail" else SECRET_QUERY)
    assert SECRET_QUERY not in log_stream.getvalue()
    for line in _tool_lines(log_stream):
        assert "query" not in json.dumps(line)


@pytest.mark.anyio
async def test_o05_unique_request_ids(log_stream: io.StringIO) -> None:
    app = _test_app()
    await _call(app, "a")
    await _call(app, "b")
    ids = [line["request_id"] for line in _tool_lines(log_stream)]
    assert len(ids) == 2
    assert ids[0] != ids[1]


def test_o06_startup_line(log_stream: io.StringIO) -> None:
    create_app()
    startup = [line for line in _lines(log_stream) if line.get("event") == "startup"]
    assert len(startup) == 1
    assert startup[0]["wcag_version"] == "2.2"
    assert len(startup[0]["data_sha256"]) == 64
    assert startup[0]["load_ms"] >= 0


def test_o07_fastmcp_logs_are_json_too() -> None:
    stream = io.StringIO()
    root = logging.getLogger()
    saved = (
        root.handlers[:],
        root.level,
        logging.getLogger("fastmcp").handlers[:],
        logging.getLogger("fastmcp").propagate,
    )
    try:
        configure_logging(stream)
        logging.getLogger("fastmcp.server").info("hello from fastmcp")
        lines = [json.loads(line) for line in stream.getvalue().splitlines()]
        assert any(line["message"] == "hello from fastmcp" for line in lines)
    finally:
        root.handlers[:], root.level = saved[0], saved[1]
        logging.getLogger("fastmcp").handlers[:] = saved[2]
        logging.getLogger("fastmcp").propagate = saved[3]
