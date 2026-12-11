"""HTTP mode and allowed hosts (plan Test Plan A-01 to A-05; research R1, R2)."""

from collections.abc import Iterator
from typing import Any

import httpx2
import pytest

from a11y_audit.server.app import ALLOWED_HOSTS_ENV, http_options
from http_server import ACCEPT, call_tool_request, initialize_request, post, running_server

PUBLIC_HOST = "a11y.example.test"


@pytest.fixture(scope="module")
def local_url() -> Iterator[str]:
    with running_server() as url:
        yield url


@pytest.fixture(scope="module")
def guarded_url() -> Iterator[str]:
    with running_server({ALLOWED_HOSTS_ENV: f" {PUBLIC_HOST} , other.example.test "}) as url:
        yield url


def result_of(response: httpx2.Response) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert "result" in body, body
    return body["result"]


def test_http_options_parse_allowed_hosts() -> None:
    assert http_options({ALLOWED_HOSTS_ENV: "a.example, b.example,,"})["allowed_hosts"] == ["a.example", "b.example"]
    assert http_options({ALLOWED_HOSTS_ENV: "a.example"})["host_origin_protection"] is True
    options = http_options({})
    assert "allowed_hosts" not in options
    assert "host_origin_protection" not in options
    assert options["stateless_http"] is True
    assert options["json_response"] is True
    assert options["path"] == "/mcp"


def test_a01_stateless_json_mode(local_url: str) -> None:
    init = post(local_url, initialize_request())
    assert result_of(init)["serverInfo"]["name"] == "a11y-audit"
    assert "mcp-session-id" not in {key.lower() for key in init.headers}
    # A second, independent request with no session ID works.
    call = result_of(post(local_url, call_tool_request("1.4.3")))
    assert call["structuredContent"]["outcome"] == "found"
    assert call["structuredContent"]["criterion"]["number"] == "1.4.3"


def test_a02_no_standalone_stream(local_url: str) -> None:
    response = httpx2.get(f"{local_url}/mcp", headers={"Accept": ACCEPT}, timeout=10)
    assert response.status_code == 405


def test_a03_allowed_hosts_set(guarded_url: str) -> None:
    assert result_of(post(guarded_url, call_tool_request("1.4.3"), host=PUBLIC_HOST))["isError"] is False
    assert result_of(post(guarded_url, call_tool_request("1.4.3"), host="other.example.test"))["isError"] is False
    rejected = post(guarded_url, call_tool_request("1.4.3"), host="evil.example")
    assert rejected.status_code == 421


def test_a04_allowed_hosts_unset_keeps_local_behavior(local_url: str) -> None:
    host = local_url.removeprefix("http://")
    assert result_of(post(local_url, call_tool_request("1.4.3"), host=host))["isError"] is False


def test_a05_oversized_request(local_url: str) -> None:
    big = result_of(post(local_url, call_tool_request("x" * 1_000_000), timeout=30))
    assert big["isError"] is True
    assert "200 characters" in big["content"][0]["text"]
    after = result_of(post(local_url, call_tool_request("1.4.3", request_id=3)))
    assert after["structuredContent"]["outcome"] == "found"
