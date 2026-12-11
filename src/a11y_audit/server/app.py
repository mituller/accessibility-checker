"""Server entry point: builds the FastMCP app and runs it over stdio or Streamable HTTP."""

import argparse
import os
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from a11y_audit.domain.lookup import CriterionIndex
from a11y_audit.domain.models import DataIntegrityError
from a11y_audit.domain.wcag_data import load_wcag
from a11y_audit.server.criterion_tool import register_criterion_tool
from a11y_audit.server.observability import ToolMetricsMiddleware, configure_logging, log_event
from a11y_audit.server.page import register_page_route

SERVER_NAME = "a11y-audit"
MCP_PATH = "/mcp"
# Comma-separated host names the hosted server answers to (research R2). When set, Host and Origin headers are
# checked strictly (DNS-rebinding protection); requests naming any other host get 421 Misdirected Request.
ALLOWED_HOSTS_ENV = "A11Y_ALLOWED_HOSTS"
INSTRUCTIONS = (
    "Helps find, understand and fix accessibility issues against the Web Content Accessibility Guidelines "
    "(WCAG). Results quote W3C text unchanged and link to the W3C source. "
    "Look up a success criterion by number, such as 1.4.3, or by name, such as Contrast (Minimum)."
)


def create_app(data_path: Path | None = None, web_dir: Path | None = None) -> FastMCP:
    """Load and verify the WCAG data, then build the server. Raises DataIntegrityError on bad data.

    `web_dir` holds the built lookup page served at `GET /` (feature 003); by default `A11Y_WEB_DIR`, else /app/web.
    """
    start = time.perf_counter()
    source, criteria = load_wcag(data_path)
    load_ms = round((time.perf_counter() - start) * 1000, 3)
    log_event(
        "startup",
        "WCAG data loaded",
        wcag_version=source.wcag_version,
        data_sha256=source.sha256,
        criteria=len(criteria),
        load_ms=load_ms,
    )
    app = FastMCP(SERVER_NAME, instructions=INSTRUCTIONS)
    app.add_middleware(ToolMetricsMiddleware())
    register_criterion_tool(app, CriterionIndex(source, criteria))
    register_page_route(app, web_dir)
    return app


def http_options(environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Options for FastMCP's HTTP transport: stateless with JSON responses (research R1), plus allowed hosts."""
    env = os.environ if environ is None else environ
    options: dict[str, Any] = {"path": MCP_PATH, "stateless_http": True, "json_response": True}
    hosts = [host.strip() for host in env.get(ALLOWED_HOSTS_ENV, "").split(",") if host.strip()]
    if hosts:
        # FastMCP 4.2.8 leaves Host/Origin checking off by default; turn it on, strictly, for the hosted server.
        options["allowed_hosts"] = hosts
        options["host_origin_protection"] = True
        # The lookup page calls /mcp from the browser (feature 003, research R3). FastMCP's same-origin check builds
        # the server's own origin from the request scheme, which is http behind the Lambda Web Adapter, so the
        # browser's https origin never matches. Allow exactly the public https origins; others still get 403.
        options["allowed_origins"] = [f"https://{host}" for host in hosts]
    return options


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=SERVER_NAME, description="Run the a11y-audit MCP server.")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio", help="default: stdio")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port (default: 8000)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, data_path: Path | None = None) -> None:
    """Command-line entry point. `data_path` is for tests only; it is not a command-line option."""
    args = parse_args(argv)
    configure_logging()
    try:
        app = create_app(data_path)
    except DataIntegrityError as exc:
        print(f"{SERVER_NAME}: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    if args.transport == "stdio":
        app.run(transport="stdio", show_banner=False)
    else:
        app.run(transport="http", host=args.host, port=args.port, show_banner=False, **http_options())


if __name__ == "__main__":
    main()
