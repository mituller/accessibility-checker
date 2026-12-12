"""The scanner page route, `GET /` (PG-01 to PG-07, restored from feature 003; 004 contracts/page-http.md)."""

import base64
import gzip
import hashlib
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest

from a11y_audit.server.app import ALLOWED_HOSTS_ENV
from http_server import call_tool_request, post, running_server

SCRIPT = 'console.log("scanner page");'
STYLE = "body { color: #1a1a1a; }"
PAGE = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>WCAG scanner</title>'
    f"<style>{STYLE}</style></head><body><h1>Look up a WCAG success criterion</h1>"
    f'<script type="module" crossorigin>{SCRIPT}</script></body></html>'
)
PUBLIC_HOST = "a11y.example.test"


def sha256_source(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


@pytest.fixture(scope="module")
def web_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("web")
    (folder / "index.html").write_text(PAGE, encoding="utf-8")
    return folder


@pytest.fixture(scope="module")
def page_url(web_dir: Path) -> Iterator[str]:
    with running_server(web_dir=web_dir) as url:
        yield url


def get(url: str, **headers: str) -> httpx2.Response:
    return httpx2.get(url, headers={"Accept-Encoding": "identity", **headers}, timeout=10)


def test_pg01_serves_the_page(page_url: str) -> None:
    response = get(f"{page_url}/")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.content == PAGE.encode()


def test_pg08_robots_txt_keeps_crawlers_out(page_url: str) -> None:
    response = get(f"{page_url}/robots.txt")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text == "User-agent: *\nDisallow: /\n"


def test_pg02_security_headers(page_url: str) -> None:
    response = get(f"{page_url}/")
    csp = response.headers["content-security-policy"]
    assert csp == (
        "default-src 'none'; "
        f"script-src {sha256_source(SCRIPT)}; "
        f"style-src {sha256_source(STYLE)}; "
        "connect-src 'self'; img-src 'self' data:; font-src data:; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "set-cookie" not in response.headers


def test_pg03_caching(page_url: str) -> None:
    first = get(f"{page_url}/")
    assert first.headers["cache-control"] == "no-cache"
    etag = first.headers["etag"]
    assert etag.startswith('"') and not etag.startswith("W/")
    again = get(f"{page_url}/", **{"If-None-Match": etag})
    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["etag"] == etag
    stale = get(f"{page_url}/", **{"If-None-Match": '"something-else"'})
    assert stale.status_code == 200


def test_pg04_compression(page_url: str) -> None:
    response = httpx2.get(f"{page_url}/", headers={"Accept-Encoding": "gzip, deflate"}, timeout=10)
    assert response.headers["content-encoding"] == "gzip"
    assert "accept-encoding" in response.headers["vary"].lower()
    # httpx2 decodes gzip itself; the decoded body is the file.
    assert response.content == PAGE.encode()
    with httpx2.stream("GET", f"{page_url}/", headers={"Accept-Encoding": "gzip"}, timeout=10) as raw:
        body = b"".join(raw.iter_raw())
    assert gzip.decompress(body) == PAGE.encode()


def test_pg05_missing_build(tmp_path: Path) -> None:
    with running_server(web_dir=tmp_path) as url:
        response = get(f"{url}/")
        assert response.status_code == 503
        assert response.headers["content-type"].startswith("text/plain")
        assert "page" in response.text.lower()
        call = post(url, call_tool_request("1.4.3"))
        assert call.json()["result"]["structuredContent"]["outcome"] == "found"


def page_records(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for record in caplog.records:
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict) and fields.get("event") == "page_request":  # pyright: ignore[reportUnknownMemberType]
            found.append({"message": record.getMessage(), **fields})  # pyright: ignore[reportUnknownArgumentType]
    return found


def test_pg06_log_and_metrics(page_url: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    get(f"{page_url}/?url=https%3A%2F%2Fsecret.example%2Fprivate-path&version=2.1&level=A")
    records = page_records(caplog)
    assert len(records) == 1
    line = records[0]
    assert line["tool"] == "page"
    assert line["status"] == 200
    assert isinstance(line["request_id"], str) and line["request_id"]
    assert isinstance(line["latency_ms"], float)
    assert line["Errors"] == 0
    assert line["Latency"] == line["latency_ms"]
    metrics = line["_aws"]["CloudWatchMetrics"][0]
    assert metrics["Namespace"] == "A11yAudit"
    assert metrics["Dimensions"] == [["tool"], []]
    logged = json.dumps(line, default=str)
    for secret in ("secret.example", "private-path", "url=", "version="):
        assert secret not in logged


def test_pg06_missing_page_counts_as_error(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    with running_server(web_dir=tmp_path) as url:
        get(f"{url}/")
    line = page_records(caplog)[-1]
    assert line["status"] == 503
    assert line["Errors"] == 1


def test_pg07_host_check(web_dir: Path) -> None:
    with running_server({ALLOWED_HOSTS_ENV: PUBLIC_HOST}, web_dir=web_dir) as url:
        assert get(f"{url}/", Host=PUBLIC_HOST).status_code == 200
        assert get(f"{url}/", Host="evil.example").status_code == 421
