"""The scanner page route, `GET /` (feature 004 contracts/page-http.md; restored from feature 003, ADR-0006).

The page is one self-contained HTML file built from `web/` (Vite with vite-plugin-singlefile). It is read once at
startup from `A11Y_WEB_DIR` (`/app/web` in the image). The Content Security Policy allows its inline script and style
by SHA-256 hash, computed here from the file, so the policy can't drift from the build. The server never reads
the query string (`url`, `version`, `level`): the page does, in the browser, and it is never logged.
"""

import base64
import gzip
import hashlib
import os
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from a11y_audit.server.observability import log_event, metric_fields

WEB_DIR_ENV = "A11Y_WEB_DIR"
DEFAULT_WEB_DIR = Path("/app/web")
PAGE_FILE = "index.html"
PAGE_TOOL = "page"
MISSING_MESSAGE = "The page is not built. The MCP endpoint is at /mcp.\n"
# A demo reached from a link, not a site for search engines; and a crawler following `/?url=` links would use up the
# shared scan limits.
ROBOTS_TXT = "User-agent: *\nDisallow: /\n"

_INLINE_SCRIPT = re.compile(r"<script\b(?![^>]*\bsrc\s*=)[^>]*>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
_INLINE_STYLE = re.compile(r"<style\b[^>]*>(.*?)</style\s*>", re.IGNORECASE | re.DOTALL)


def _hash_source(text: str) -> str:
    digest = base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")
    return f"'sha256-{digest}'"


def _sources(pattern: re.Pattern[str], html: str) -> str:
    hashes = sorted({_hash_source(match) for match in pattern.findall(html)})
    return " ".join(hashes) if hashes else "'none'"


def content_security_policy(html: str) -> str:
    """The page's CSP: nothing allowed by default, inline script and style allowed by hash (research R8)."""
    return (
        "default-src 'none'; "
        f"script-src {_sources(_INLINE_SCRIPT, html)}; "
        f"style-src {_sources(_INLINE_STYLE, html)}; "
        "connect-src 'self'; img-src 'self' data:; font-src data:; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"
    )


@dataclass(frozen=True)
class Page:
    body: bytes
    gzipped: bytes
    etag: str
    csp: str


def load_page(web_dir: Path) -> Page | None:
    """Read and prepare the built page, or None when the build is missing."""
    path = web_dir / PAGE_FILE
    if not path.is_file():
        return None
    body = path.read_bytes()
    html = body.decode("utf-8")
    etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
    return Page(body=body, gzipped=gzip.compress(body, mtime=0), etag=etag, csp=content_security_policy(html))


def _accepts_gzip(header: str) -> bool:
    for part in header.split(","):
        token, _, params = part.strip().partition(";")
        if token.strip().lower() in ("gzip", "*"):
            quality = params.strip().lower()
            return quality not in ("q=0", "q=0.0", "q=0.00", "q=0.000")
    return False


def _etag_matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    candidates = {item.strip().removeprefix("W/") for item in header.split(",")}
    return etag in candidates or "*" in candidates


def page_response(page: Page | None, request: Request) -> Response:
    if page is None:
        return PlainTextResponse(MISSING_MESSAGE, status_code=503, headers={"Cache-Control": "no-store"})
    headers = {
        "Cache-Control": "no-cache",
        "ETag": page.etag,
        "Content-Security-Policy": page.csp,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Vary": "Accept-Encoding",
    }
    if _etag_matches(request.headers.get("if-none-match"), page.etag):
        return Response(status_code=304, headers=headers)
    if _accepts_gzip(request.headers.get("accept-encoding", "")):
        headers["Content-Encoding"] = "gzip"
        return Response(page.gzipped, media_type="text/html; charset=utf-8", headers=headers)
    return Response(page.body, media_type="text/html; charset=utf-8", headers=headers)


def robots_response() -> Response:
    return PlainTextResponse(ROBOTS_TXT, headers={"Cache-Control": "public, max-age=86400"})


def register_page_route(app: FastMCP, web_dir: Path | None = None) -> None:
    """Serve the built page at `GET /`, with one JSON log line and `tool=page` metrics per request."""
    folder = web_dir if web_dir is not None else Path(os.environ.get(WEB_DIR_ENV, str(DEFAULT_WEB_DIR)))
    page = load_page(folder)

    @app.custom_route("/", methods=["GET"], name="scanner_page", include_in_schema=False)
    async def scanner_page(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        request_id = uuid.uuid4().hex
        start = time.perf_counter()
        response = page_response(page, request)
        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        errors = 1 if response.status_code >= 500 else 0
        # No path or query string: the query holds the address being scanned (CR-009).
        log_event(
            "page_request",
            f"{PAGE_TOOL} {response.status_code}",
            request_id=request_id,
            tool=PAGE_TOOL,
            status=response.status_code,
            latency_ms=latency_ms,
            **metric_fields(latency_ms, errors),
        )
        return response

    @app.custom_route("/robots.txt", methods=["GET"], name="robots", include_in_schema=False)
    async def robots(_request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        return robots_response()
