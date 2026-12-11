"""O-01 to O-09: JSON logging and Embedded Metric Format metrics (research R8, R9)."""

import io
import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult

from a11y_audit.domain.lookup import CriterionIndex
from a11y_audit.domain.models import InputError
from a11y_audit.domain.wcag_data import load_wcag
from a11y_audit.server.app import create_app
from a11y_audit.server.observability import JsonFormatter, ToolMetricsMiddleware, configure_logging, scan_log_fields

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
        if query == "crash":
            raise RuntimeError("crashed on purpose")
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
    assert directive["Dimensions"] == [["tool"], []]  # O-09: per tool, plus one series for all tools
    assert {m["Name"]: m["Unit"] for m in directive["Metrics"]} == {"Latency": "Milliseconds", "Errors": "Count"}
    assert isinstance(line["_aws"]["Timestamp"], int)
    assert line["Latency"] == line["latency_ms"]
    assert line["Errors"] == 0


@pytest.mark.anyio
@pytest.mark.parametrize(("query", "error"), [("fail", "ToolError"), ("crash", "RuntimeError")])
async def test_o03_error_call_counts_one_error(log_stream: io.StringIO, query: str, error: str) -> None:
    await _call(_test_app(), query)
    line = _tool_lines(log_stream)[0]
    assert line["Errors"] == 1
    assert line["outcome"] == "error"
    assert line["error"] == error


@pytest.mark.anyio
async def test_o03_success_counts_no_error(log_stream: io.StringIO) -> None:
    await _call(_test_app(), "x")
    assert _tool_lines(log_stream)[0]["Errors"] == 0


@pytest.mark.anyio
async def test_o03_internal_failure_in_real_tool(log_stream: io.StringIO, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(self: CriterionIndex, query: str) -> None:
        raise RuntimeError("index broke")

    monkeypatch.setattr(CriterionIndex, "lookup", broken)
    async with Client(create_app()) as client:
        result = await client.call_tool("get_criterion", {"query": "1.4.3"}, raise_on_error=False)
    assert result.is_error
    line = _tool_lines(log_stream)[0]
    assert line["Errors"] == 1
    assert line["outcome"] == "error"
    assert line["error"] == "RuntimeError"


@pytest.mark.anyio
@pytest.mark.parametrize("query", ["", "   ", "x" * 201])
async def test_o08_invalid_input_is_not_an_error(log_stream: io.StringIO, query: str) -> None:
    async with Client(create_app()) as client:
        result = await client.call_tool("get_criterion", {"query": query}, raise_on_error=False)
    assert result.is_error  # the tool's answer is unchanged from feature 001 (contract C-10)
    message = "".join(getattr(block, "text", "") for block in result.content)
    assert message
    with pytest.raises(InputError) as raised:
        CriterionIndex(*load_wcag()).lookup(query)
    assert message == str(raised.value)
    line = _tool_lines(log_stream)[0]
    assert line["outcome"] == "invalid_input"
    assert line["Errors"] == 0
    assert line["error"] is None
    if query.strip():
        assert query not in log_stream.getvalue()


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


SCAN_PATH = "/private/account?token=abc123"
SCAN_TITLE = "Secret page title"


def _scan_result(outcome: str, reason: str | None, *, page: bool = True) -> dict[str, Any]:
    return {
        "outcome": outcome,
        "reason": reason,
        "message": "words",
        "requested_url": f"https://shop.example{SCAN_PATH}",
        "final_url": f"https://www.shop.example{SCAN_PATH}" if page else None,
        "page": {"http_status": 200, "title": SCAN_TITLE, "loaded_fully": True, "unscanned_frames": 0,
                 "bytes_loaded": 12345} if page else None,
        "summary": {"failures": 3, "failed_criteria": 2, "needs_review_items": 1, "best_practice_failures": 4,
                    "text": "Found 3 failures"} if outcome == "completed" else None,
        "criteria": [{"findings": [{"html_excerpt": "<img src=secret.png>"}]}],
    }  # fmt: skip


def _scan_app(structured: dict[str, Any]) -> FastMCP:
    app = FastMCP("test")
    app.add_middleware(ToolMetricsMiddleware())

    @app.tool
    def scan_page(url: str) -> ToolResult:  # pyright: ignore[reportUnusedFunction]
        return ToolResult(content="scan", structured_content=structured)

    return app


async def _scan(structured: dict[str, Any]) -> dict[str, Any]:
    async with Client(_scan_app(structured)) as client:
        await client.call_tool("scan_page", {"url": f"https://shop.example{SCAN_PATH}"})
    return structured


@pytest.mark.anyio
async def test_o10_scan_logs_host_counts_and_bytes_only(log_stream: io.StringIO) -> None:
    """T022 (004 research R9, CR-009)."""
    await _scan(_scan_result("completed", None))
    line = _tool_lines(log_stream)[0]
    assert line["tool"] == "scan_page"
    assert line["outcome"] == "completed"
    assert line["reason"] is None
    assert line["host"] == "www.shop.example"
    assert line["bytes_loaded"] == 12345
    assert (line["failures"], line["failed_criteria"], line["needs_review_items"], line["best_practice_failures"]) == (
        3, 2, 1, 4,
    )  # fmt: skip
    assert line["Errors"] == 0
    raw = log_stream.getvalue()
    for secret in ("/private", "token", "abc123", SCAN_TITLE, "secret.png", "Found 3 failures"):
        assert secret not in raw


@pytest.mark.anyio
async def test_o11_refused_scan_logs_reason_not_address(log_stream: io.StringIO) -> None:
    await _scan(_scan_result("refused", "address_not_allowed", page=False))
    line = _tool_lines(log_stream)[0]
    assert line["reason"] == "address_not_allowed"
    assert "host" not in line
    assert "shop.example" not in log_stream.getvalue()
    assert line["Errors"] == 0


@pytest.mark.anyio
@pytest.mark.parametrize(("reason", "errors"), [("engine_error", 1), ("limit_unavailable", 1), ("timed_out", 0)])
async def test_o12_server_side_scan_failures_count_as_errors(log_stream: io.StringIO, reason: str, errors: int) -> None:
    await _scan(_scan_result("failed", reason, page=False))
    line = _tool_lines(log_stream)[0]
    assert line["Errors"] == errors
    assert line["error"] == (reason if errors else None)


def test_o13_scan_log_fields_without_page() -> None:
    fields = scan_log_fields({"outcome": "busy", "reason": None, "requested_url": "https://a.example/x"})
    assert fields == {"reason": None, "host": "a.example"}
