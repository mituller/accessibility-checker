"""Run the server's real HTTP app with uvicorn in a background thread, for HTTP-level tests."""

import socket
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx2
import uvicorn

from a11y_audit.server.app import create_app, http_options

ACCEPT = "application/json, text/event-stream"
PROTOCOL_VERSION = "2025-06-18"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def running_server(environ: Mapping[str, str] | None = None, web_dir: Path | None = None) -> Iterator[str]:
    """Yield the base URL (`http://127.0.0.1:<port>`) of a server built exactly as `main()` builds it.

    `web_dir` is the folder holding the built scanner page (feature 004); by default, none.
    """
    options = http_options(environ or {})
    asgi = create_app(web_dir=web_dir).http_app(**options)
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(asgi, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("test server did not start")
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def rpc(method: str, params: dict[str, Any] | None = None, request_id: int = 1) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}


def initialize_request() -> dict[str, Any]:
    return rpc(
        "initialize",
        {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "a11y-audit-tests", "version": "0"},
        },
    )


def call_tool_request(query: str, request_id: int = 2) -> dict[str, Any]:
    return rpc("tools/call", {"name": "get_criterion", "arguments": {"query": query}}, request_id)


def post(
    url: str, body: dict[str, Any], host: str | None = None, timeout: float = 10, origin: str | None = None
) -> httpx2.Response:
    headers = {"Accept": ACCEPT, "Content-Type": "application/json", "MCP-Protocol-Version": PROTOCOL_VERSION}
    if host is not None:
        headers["Host"] = host
    if origin is not None:
        headers["Origin"] = origin
    return httpx2.post(f"{url}/mcp", json=body, headers=headers, timeout=timeout)
