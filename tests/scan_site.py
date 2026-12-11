"""A local server for the scan fixture pages (tests/fixtures/scan_pages), plus a few paths for error cases.

Frames "from another site" come from `localhost` on the same server, a different origin from `127.0.0.1`.
Scans reach it only with the test address policy (LOOPBACK_ALLOWED).
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

PAGES = Path(__file__).resolve().parent / "fixtures" / "scan_pages"
PAGE_NAMES = sorted(p.name for p in PAGES.iterdir() if p.is_dir())


class Handler(SimpleHTTPRequestHandler):
    """Serves the fixture pages, plus a few special paths for error cases."""

    cross_origin = ""

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path.startswith("/redirect/"):
            n = int(path.rsplit("/", 1)[1])
            # /redirect/n redirects n times, then lands on the clean page.
            self._send(302, b"", {"Location": f"/redirect/{n - 1}" if n > 1 else "/clean/index.html"})
        elif path == "/to-private":
            self._send(302, b"", {"Location": "http://10.0.0.1/"})
        elif path == "/missing":
            self._send(404, b"<!doctype html><title>Not found</title>", {"Content-Type": "text/html"})
        elif path == "/plain":
            self._send(200, b"just text", {"Content-Type": "text/plain"})
        elif path == "/hang":
            threading.Event().wait(30)
        elif path.endswith(".html") and "{{" in (text := self._read(path)):
            body = text.replace("{{CROSS_ORIGIN}}", self.cross_origin).encode()
            self._send(200, body, {"Content-Type": "text/html; charset=utf-8"})
        else:
            super().do_GET()

    def _read(self, path: str) -> str:
        file = PAGES / path.lstrip("/")
        return file.read_text(encoding="utf-8") if file.is_file() else ""

    def _send(self, status: int, body: bytes, headers: dict[str, str]) -> None:
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def fixture_site() -> Iterator[str]:
    """Serve the fixture pages on 127.0.0.1 and yield the base URL."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(PAGES)))
    server.daemon_threads = True
    port = server.server_address[1]
    Handler.cross_origin = f"http://localhost:{port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
