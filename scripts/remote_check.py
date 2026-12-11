"""Check a running a11y-audit server over MCP Streamable HTTP (research R9; FR-012, SC-001).

Default check: call `get_criterion("1.4.3")` and require outcome "found" for 1.4.3. Retries allow for a cold start.
`--full`: run feature 001's quickstart scenarios 1-10 against the server and in-process, and compare them.
`--page`: also open the lookup page at the same address in headless Chromium and look up 1.4.3 through it
(feature 003, research R9). Needs `npm ci` and `npx playwright install chromium` in web/.

Usage: uv run scripts/remote_check.py --url https://a11y.<domain>/mcp [--full] [--page]
Exit status: 0 when the check passes, 1 when it fails.
"""

import argparse
import asyncio
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
from fastmcp import Client, FastMCP
from fastmcp.client.transports import StreamableHttpTransport

from a11y_audit.server.app import create_app

TOOL = "get_criterion"
DEFAULT_QUERY = "1.4.3"
# Feature 001 quickstart scenarios 1-10 (specs/001-wcag-criterion-lookup/quickstart.md).
QUICKSTART_QUERIES: tuple[str, ...] = (
    "1.4.3",
    "focus visible",
    "1.4.1",
    "1.1.1",
    "2.4.11",
    "contrast",
    "4.1.1",
    "9.9.9",
    "1.4",
    "   ",
)


@dataclass(frozen=True)
class Answer:
    is_error: bool
    structured: dict[str, Any] | None
    text: str


async def _ask(client: Client[Any], query: str) -> Answer:
    result = await client.call_tool(TOOL, {"query": query}, raise_on_error=False)
    text = "".join(getattr(block, "text", "") for block in result.content)
    return Answer(is_error=result.is_error, structured=result.structured_content, text=text)


def _remote(url: str, timeout: float) -> Client[StreamableHttpTransport]:
    return Client(StreamableHttpTransport(url), timeout=timeout)


async def check_once(url: str, query: str = DEFAULT_QUERY, timeout: float = 15) -> str | None:
    """Return None when the answer is a "found" result for the query's criterion, else the reason in words."""
    async with _remote(url, timeout) as client:
        answer = await _ask(client, query)
    if answer.is_error or answer.structured is None:
        return f"the server answered {query!r} with an error: {answer.text[:200]}"
    outcome = answer.structured.get("outcome")
    criterion: dict[str, Any] = answer.structured.get("criterion") or {}
    if outcome != "found":
        return f"expected outcome found for {query!r}, but the outcome was {outcome}"
    if criterion.get("number") != query.strip():
        return f"expected success criterion {query.strip()}, but got {criterion.get('number')}"
    return None


def check(
    url: str,
    *,
    query: str = DEFAULT_QUERY,
    retries: int = 4,
    delay: float = 5,
    timeout: float = 15,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[bool, str]:
    """Run `check_once` up to `retries` times, `delay` seconds apart. Returns (passed, message in words)."""
    reason = "no attempt was made"
    for attempt in range(1, retries + 1):
        try:
            failure = asyncio.run(check_once(url, query, timeout))
        except Exception as exc:  # connection refused, TLS, timeout, HTTP error...
            failure = f"could not reach the server at {url} ({type(exc).__name__}: {str(exc)[:200]})"
        if failure is None:
            return True, f"Check passed: found {query.strip()} at {url} (attempt {attempt} of {retries})."
        reason = failure
        if attempt < retries:
            sleep(delay)
    return False, f"Check failed after {retries} attempts: {reason}."


# The public stage allows 1 request per second (bursts of 10), so the full comparison paces its requests to stay
# under the limit instead of being throttled part-way through.
FULL_PACE_SECONDS = 1.1


async def compare_full(
    url: str, timeout: float = 15, local: FastMCP | None = None, pace: float = FULL_PACE_SECONDS
) -> list[str]:
    """Compare tool listing and quickstart scenarios 1-10 between the server and an in-process app."""
    differences: list[str] = []
    async with _remote(url, timeout) as remote, Client(local or create_app()) as here:
        remote_tools = {tool.name: tool for tool in await remote.list_tools()}
        local_tools = {tool.name: tool for tool in await here.list_tools()}
        if sorted(remote_tools) != sorted(local_tools):
            differences.append(f"tools differ: server has {sorted(remote_tools)}, local has {sorted(local_tools)}")
        for name in sorted(set(remote_tools) & set(local_tools)):
            r, h = remote_tools[name], local_tools[name]
            if (r.description, r.input_schema, r.output_schema) != (h.description, h.input_schema, h.output_schema):
                differences.append(f"tool {name}: description or schemas differ")
        for number, query in enumerate(QUICKSTART_QUERIES, start=1):
            await asyncio.sleep(pace)
            if await _ask(remote, query) != await _ask(here, query):
                differences.append(f"scenario {number} ({query!r}): the server's answer differs from the local one")
    return differences


# --- The page check (feature 003) ---------------------------------------------------------------------------------

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
PAGE_CHECK_COMMAND = ("npx", "playwright", "test", "e2e/live-check.spec.ts", "--project=chromium")
Runner = Callable[[Sequence[str], Mapping[str, str], Path], int]


def _run(command: Sequence[str], env: Mapping[str, str], cwd: Path) -> int:
    return subprocess.run(list(command), env=dict(env), cwd=cwd, check=False).returncode


def origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def page_check(
    url: str,
    *,
    retries: int = 3,
    delay: float = 5,
    runner: Runner = _run,
    environ: Mapping[str, str] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[bool, str]:
    """Look up 1.4.3 through the page at the URL's origin, in headless Chromium. Returns (passed, message)."""
    origin = origin_of(url)
    env = {**(os.environ if environ is None else environ), "BASE_URL": origin}
    for attempt in range(1, retries + 1):
        if runner(PAGE_CHECK_COMMAND, env, WEB_DIR) == 0:
            return True, f"Page check passed: the page at {origin}/ looked up 1.4.3 (attempt {attempt} of {retries})."
        if attempt < retries:
            sleep(delay)
    return False, (
        f"Page check failed after {retries} attempts: the page at {origin}/ did not show 1.4.3 Contrast (Minimum). "
        "The Playwright output above has the details."
    )


def serves_page(url: str, timeout: float = 10) -> bool:
    """True when `GET /` at the URL's origin answers 200 with HTML (feature 003 versions do; older ones don't)."""
    try:
        response = httpx2.get(f"{origin_of(url)}/", timeout=timeout)
    except Exception:
        return False
    return response.status_code == 200 and response.headers.get("content-type", "").startswith("text/html")


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="remote_check", description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--url", required=True, help="MCP endpoint, for example https://a11y.example.com/mcp")
    parser.add_argument("--retries", type=int, default=4, help="attempts before giving up (default 4)")
    parser.add_argument("--delay", type=float, default=5, help="seconds between attempts (default 5)")
    parser.add_argument("--timeout", type=float, default=15, help="seconds per attempt (default 15)")
    parser.add_argument("--full", action="store_true", help="also compare quickstart scenarios 1-10 with a local run")
    parser.add_argument("--page", action="store_true", help="also look up 1.4.3 through the web page (Chromium)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    passed, message = check(args.url, retries=args.retries, delay=args.delay, timeout=args.timeout)
    print(message)
    if not passed:
        return 1
    if args.full:
        differences = asyncio.run(compare_full(args.url, args.timeout, pace=FULL_PACE_SECONDS))
        if differences:
            print(f"Comparison failed: {len(differences)} of {len(QUICKSTART_QUERIES) + 1} checks differ.")
            for difference in differences:
                print(f"- {difference}")
            return 1
        print(f"Comparison passed: the tool listing and all {len(QUICKSTART_QUERIES)} scenarios match a local run.")
    if args.page:
        page_passed, page_message = page_check(args.url)
        print(page_message)
        if not page_passed:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
