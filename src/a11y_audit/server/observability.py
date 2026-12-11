"""Structured JSON logs and per-tool metrics (constitution Principle VII; research R9).

Each tool call writes one JSON line with request ID, tool name, outcome and latency. The line also carries a
CloudWatch Embedded Metric Format block, so once deployed CloudWatch turns it into `Latency` and `Errors`
metrics, per tool and for all tools together, with no extra service. Rejected input is logged with outcome
`invalid_input` and is not counted as an error (research R8). Tool arguments (the user's query) are never logged.
"""

import json
import logging
import sys
import time
import uuid
from datetime import UTC, datetime
from typing import Any, TextIO

import fastmcp
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult
from mcp import types as mcp_types

from a11y_audit.server.criterion_tool import InvalidQueryError

logger = logging.getLogger("a11y_audit")

METRICS_NAMESPACE = "A11yAudit"


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Structured fields come from `extra={"fields": {...}}`."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)  # pyright: ignore[reportUnknownArgumentType]
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(stream: TextIO | None = None, level: int = logging.INFO) -> None:
    """Send all logs, including FastMCP's own, to stderr as JSON. stdout is reserved for the stdio transport."""
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # FastMCP installs its own human-readable handlers on the "fastmcp" logger and stops propagation.
    # Turn that off so its records reach the JSON handler too (constitution Principle VII).
    fastmcp.settings.log_enabled = False
    fastmcp_logger = logging.getLogger("fastmcp")
    fastmcp_logger.handlers.clear()
    fastmcp_logger.propagate = True


def log_event(event: str, message: str, **fields: Any) -> None:
    logger.info(message, extra={"fields": {"event": event, **fields}})


def metric_fields(latency_ms: float, errors: int) -> dict[str, Any]:
    """Embedded Metric Format fields: `Latency` and `Errors`, per tool and for all tools together."""
    return {
        "Latency": latency_ms,
        "Errors": errors,
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": METRICS_NAMESPACE,
                    "Dimensions": [["tool"], []],
                    "Metrics": [
                        {"Name": "Latency", "Unit": "Milliseconds"},
                        {"Name": "Errors", "Unit": "Count"},
                    ],
                }
            ],
        },
    }


def _outcome(result: ToolResult) -> str:
    structured = result.structured_content
    if isinstance(structured, dict) and isinstance(structured.get("outcome"), str):
        return str(structured["outcome"])
    return "ok"


class ToolMetricsMiddleware(Middleware):
    """Log one JSON line, with Embedded Metric Format metrics, for every tool call."""

    async def on_call_tool(
        self,
        context: MiddlewareContext[mcp_types.CallToolRequestParams],
        call_next: CallNext[mcp_types.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        request_id = uuid.uuid4().hex
        tool = context.message.name
        start = time.perf_counter()
        outcome = "error"
        error: str | None = None
        try:
            result = await call_next(context)
            outcome = _outcome(result)
            return result
        except InvalidQueryError:
            outcome = "invalid_input"
            raise
        except Exception as exc:
            # Name the underlying failure: FastMCP and the tools wrap internal exceptions in ToolError.
            error = type(exc.__cause__ or exc).__name__
            raise
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000, 3)
            errors = 0 if error is None else 1
            log_event(
                "tool_call",
                f"{tool} {outcome}",
                request_id=request_id,
                tool=tool,
                outcome=outcome,
                latency_ms=latency_ms,
                error=error,
                **metric_fields(latency_ms, errors),
            )
