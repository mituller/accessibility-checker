"""Server entry point: builds the FastMCP app and runs it over stdio or Streamable HTTP."""

import argparse
import asyncio
import os
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from a11y_audit.domain.lookup import CriterionIndex
from a11y_audit.domain.models import DataIntegrityError
from a11y_audit.domain.scan.address import LOOPBACK_ALLOWED, PUBLIC_ONLY, ScanTarget
from a11y_audit.domain.scan.browser import scan_html
from a11y_audit.domain.scan.limiter import limiter_from_env
from a11y_audit.domain.scan.mapping import load_axe
from a11y_audit.domain.scan.scanner import Scanner
from a11y_audit.domain.wcag_data import load_wcag
from a11y_audit.server.criterion_tool import register_criterion_tool
from a11y_audit.server.observability import ToolMetricsMiddleware, configure_logging, log_event
from a11y_audit.server.page import register_page_route
from a11y_audit.server.scan_tool import register_scan_tool

SERVER_NAME = "a11y-audit"
MCP_PATH = "/mcp"
# Comma-separated host names the hosted server answers to (research R2). When set, Host and Origin headers are
# checked strictly (DNS-rebinding protection); requests naming any other host get 421 Misdirected Request.
ALLOWED_HOSTS_ENV = "A11Y_ALLOWED_HOSTS"
# Set by Lambda in every function; `--allow-loopback-scans` refuses to start when it is present.
LAMBDA_ENV = "AWS_LAMBDA_FUNCTION_NAME"
INSTRUCTIONS = (
    "Helps find, understand and fix accessibility issues against the Web Content Accessibility Guidelines "
    "(WCAG). Results quote W3C text unchanged and link to the W3C source. "
    "Look up a success criterion by number, such as 1.4.3, or by name, such as Contrast (Minimum). "
    "Scan one public web page with automated checks to find failures by success criterion; automated checks find "
    "only some problems, so a scan never shows that a page meets WCAG."
)


def create_app(
    data_path: Path | None = None,
    web_dir: Path | None = None,
    *,
    scanner: Scanner | None = None,
    allow_loopback_scans: bool = False,
) -> FastMCP:
    """Load and verify the WCAG and axe data, then build the server. Raises DataIntegrityError on bad data.

    `web_dir` holds the built scanner page served at `GET /`; by default `A11Y_WEB_DIR`, else /app/web.
    `scanner` replaces the real one (tests). `allow_loopback_scans` lets scans reach 127.0.0.1 and localhost on
    any port, for local development and the page's end-to-end test only (never hosted).
    """
    start = time.perf_counter()
    source, criteria = load_wcag(data_path)
    axe = load_axe(criteria)
    load_ms = round((time.perf_counter() - start) * 1000, 3)
    log_event(
        "startup",
        "WCAG data loaded",
        wcag_version=source.wcag_version,
        data_sha256=source.sha256,
        criteria=len(criteria),
        axe_version=axe.manifest.version,
        axe_rules=len(axe.rule_map.rules),
        load_ms=load_ms,
    )
    if scanner is None:
        policy = LOOPBACK_ALLOWED if allow_loopback_scans else PUBLIC_ONLY
        scanner = Scanner(axe=axe, limiter=limiter_from_env(), policy=policy)
    app = FastMCP(SERVER_NAME, instructions=INSTRUCTIONS)
    app.add_middleware(ToolMetricsMiddleware())
    register_criterion_tool(app, CriterionIndex(source, criteria))
    register_scan_tool(app, scanner, source)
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
        # The scanner page calls /mcp from the browser (ADR-0006). FastMCP's same-origin check builds the server's
        # own origin from the request scheme, which is http behind the Lambda Web Adapter, so the browser's https
        # origin never matches. Allow exactly the public https origins; others still get 403.
        options["allowed_origins"] = [f"https://{host}" for host in hosts]
    return options


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=SERVER_NAME, description="Run the a11y-audit MCP server.")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio", help="default: stdio")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port (default: 8000)")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="scan a built-in page in the headless browser (no network), then exit 0 if the known failure is found",
    )
    parser.add_argument(
        "--allow-loopback-scans",
        action="store_true",
        help="development only: let scans reach 127.0.0.1 and localhost on any port (refused on Lambda)",
    )
    return parser.parse_args(argv)


# The self-test page has one known automated failure: an image with no text alternative (1.1.1, image-alt).
SELF_TEST_PAGE = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>a11y-audit self-test</title></head>'
    '<body><main><h1>Self-test</h1><img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" width="8" height="8">'
    "</main></body></html>"
)
SELF_TEST_RULE = "image-alt"


def run_self_test(data_path: Path | None = None) -> bool:
    """Scan SELF_TEST_PAGE with the real browser and axe; True only if axe reports the known failure."""
    start = time.perf_counter()
    try:
        _, criteria = load_wcag(data_path)
        axe = load_axe(criteria)
        result = asyncio.run(
            scan_html(SELF_TEST_PAGE, axe_script=axe.script, rules=axe.rule_map.rules_to_run(ScanTarget()))
        )
        found = [str(item["id"]) for item in result.axe["violations"]]
        ok = SELF_TEST_RULE in found
        error = None
    except Exception as exc:  # the self-test reports any failure as a failed check
        ok, found, error = False, [], f"{type(exc).__name__}: {exc}"
    log_event(
        "self_test",
        "self-test passed" if ok else "self-test failed",
        passed=ok,
        violations=found,
        error=error,
        latency_ms=round((time.perf_counter() - start) * 1000, 3),
    )
    return ok


def main(argv: list[str] | None = None, data_path: Path | None = None) -> None:
    """Command-line entry point. `data_path` is for tests only; it is not a command-line option."""
    args = parse_args(argv)
    configure_logging()
    if args.self_test:
        raise SystemExit(0 if run_self_test(data_path) else 1)
    if args.allow_loopback_scans and os.environ.get(LAMBDA_ENV):
        print(f"{SERVER_NAME}: --allow-loopback-scans is for local development and can't be used on Lambda",
              file=sys.stderr)  # fmt: skip
        raise SystemExit(2)
    try:
        app = create_app(data_path, allow_loopback_scans=args.allow_loopback_scans)
    except DataIntegrityError as exc:
        print(f"{SERVER_NAME}: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    if args.transport == "stdio":
        app.run(transport="stdio", show_banner=False)
    else:
        app.run(transport="http", host=args.host, port=args.port, show_banner=False, **http_options())


if __name__ == "__main__":
    main()
