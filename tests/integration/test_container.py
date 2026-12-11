"""The server's container image (feature 002 K-01 to K-06; feature 004 K-07 to K-09, T057). Needs Docker:
`pytest -m container`."""

import json
import shutil
import subprocess
import time
import uuid
from collections.abc import Iterator
from pathlib import Path

import httpx2
import pytest

from http_server import call_tool_request, free_port, post

pytestmark = pytest.mark.container

REPO_ROOT = Path(__file__).resolve().parents[2]
IMAGE = "a11y-audit:container-test"
PUBLIC_HOST = "a11y.example.test"


def docker(*args: str, check: bool = True, timeout: float = 900) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check, timeout=timeout)


@pytest.fixture(scope="module")
def image() -> str:
    if shutil.which("docker") is None or docker("info", check=False, timeout=60).returncode != 0:
        pytest.fail("Docker is not available; the container tests need a running Docker daemon")
    result = docker("build", "--platform", "linux/arm64", "-t", IMAGE, str(REPO_ROOT), check=False)
    assert result.returncode == 0, result.stderr[-4000:]
    return IMAGE


@pytest.fixture(scope="module")
def container(image: str) -> Iterator[tuple[str, str]]:
    """Run like Lambda: read-only root filesystem, writable /tmp only. Yields (base URL, container name)."""
    name = f"a11y-audit-test-{uuid.uuid4().hex[:8]}"
    port = free_port()
    docker(
        "run", "-d", "--rm", "--name", name, "--platform", "linux/arm64",
        "--read-only", "--tmpfs", "/tmp",
        "-e", f"A11Y_ALLOWED_HOSTS={PUBLIC_HOST}",
        "-p", f"127.0.0.1:{port}:8080",
        image,
    )  # fmt: skip
    url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 60
        while True:
            try:
                if post(url, call_tool_request("1.4.3"), host=PUBLIC_HOST, timeout=2).status_code == 200:
                    break
            except Exception:
                pass
            if time.monotonic() > deadline:
                logs = docker("logs", name, check=False).stderr
                pytest.fail(f"container did not start serving within 60 s:\n{logs[-4000:]}")
            time.sleep(0.5)
        yield url, name
    finally:
        docker("rm", "-f", name, check=False)


def test_k01_builds_for_arm64(image: str) -> None:
    inspect = json.loads(docker("image", "inspect", image).stdout)[0]
    assert inspect["Architecture"] == "arm64"
    assert inspect["Os"] == "linux"


def test_k02_serves_with_public_host_on_read_only_filesystem(container: tuple[str, str]) -> None:
    url, _ = container
    response = post(url, call_tool_request("1.4.3"), host=PUBLIC_HOST)
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["structuredContent"]["outcome"] == "found"
    assert result["structuredContent"]["criterion"]["number"] == "1.4.3"


def test_k03_rejects_other_hosts(container: tuple[str, str]) -> None:
    url, _ = container
    assert post(url, call_tool_request("1.4.3"), host="other.example").status_code == 421


def test_k04_image_contents(image: str) -> None:
    script = (
        "import os,sys;"
        "need=['/opt/extensions/lambda-adapter'];"
        "banned=['/src','/.git','/app/tests','/app/specs','/app/.git','/app/infra'];"
        "missing=[p for p in need if not os.path.exists(p)];"
        "present=[p for p in banned if os.path.exists(p)];"
        "envs=[os.path.join(r,f) for r,_,fs in os.walk('/app') for f in fs if f.startswith('.env')];"
        "print(missing,present,envs);"
        "sys.exit(1 if missing or present or envs else 0)"
    )
    result = docker(
        "run", "--rm", "--platform", "linux/arm64", "--entrypoint", "python", image, "-c", script, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_k05_runs_as_non_root(image: str) -> None:
    result = docker("run", "--rm", "--platform", "linux/arm64", "--entrypoint", "id", image, "-u")
    assert result.stdout.strip() != "0"


def test_k06_startup_log_line(container: tuple[str, str]) -> None:
    _, name = container
    logs = docker("logs", name).stderr
    startup = [json.loads(line) for line in logs.splitlines() if '"event": "startup"' in line]
    assert len(startup) == 1
    assert startup[0]["wcag_version"] == "2.2"
    assert len(startup[0]["data_sha256"]) == 64


# --- Feature 004: the scanner and its page (T057) ----------------------------------------------------------------


def lambda_like_run(image: str, *args: str, env: tuple[str, ...] = ()) -> subprocess.CompletedProcess[str]:
    """`docker run` as Lambda runs the image: read-only root filesystem, writable /tmp only."""
    env_args = [part for pair in (("-e", e) for e in env) for part in pair]
    return docker(
        "run", "--rm", "--platform", "linux/arm64", "--read-only", "--tmpfs", "/tmp", *env_args, image, *args,
        check=False, timeout=300,
    )  # fmt: skip


def test_k07_self_test_scans_with_the_real_browser(image: str) -> None:
    result = lambda_like_run(image, "a11y-audit", "--self-test")
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-4000:]
    events = [json.loads(line) for line in result.stderr.splitlines() if '"event": "self_test"' in line]
    assert len(events) == 1
    assert events[0]["passed"] is True
    assert "image-alt" in events[0]["violations"]


def test_k08_serves_the_scan_page(container: tuple[str, str]) -> None:
    url, _ = container
    response = httpx2.get(f"{url}/", headers={"Host": PUBLIC_HOST}, timeout=10)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Scan a web page for WCAG failures" in response.text
    assert "script-src 'sha256-" in response.headers["content-security-policy"]


def test_k08_lists_both_tools(container: tuple[str, str]) -> None:
    url, _ = container
    response = post(url, {"jsonrpc": "2.0", "id": 3, "method": "tools/list"}, host=PUBLIC_HOST)
    assert response.status_code == 200
    assert sorted(tool["name"] for tool in response.json()["result"]["tools"]) == ["get_criterion", "scan_page"]


def test_k09_refuses_loopback_scans_on_lambda(image: str) -> None:
    on_lambda = ("AWS_LAMBDA_FUNCTION_NAME=a11y-audit",)
    result = lambda_like_run(image, "a11y-audit", "--transport", "http", "--allow-loopback-scans", env=on_lambda)
    assert result.returncode == 2
    assert "--allow-loopback-scans" in result.stderr


def test_k10_tini_reaps_the_browsers_children(container: tuple[str, str]) -> None:
    # Exited Chromium processes are reparented to PID 1; without an init that reaps them they pile up as zombies.
    # No -s (subreaper): Lambda refuses that call and tini exits, so the server never starts (second deploy of 004).
    _, name = container
    result = docker("exec", name, "cat", "/proc/1/cmdline", check=False)
    assert result.stdout.split("\0")[:2] == ["/usr/bin/tini", "--"], result.stdout
    assert "-s" not in result.stdout.split("\0")


def test_k11_starts_when_tini_is_not_pid_1(image: str) -> None:
    # On Lambda, Lambda's own init is PID 1 and tini runs under it; `docker run --init` gives the same layout.
    result = docker(
        "run", "--rm", "--init", "--platform", "linux/arm64", "--read-only", "--tmpfs", "/tmp",
        image, "a11y-audit", "--self-test", check=False, timeout=300,
    )  # fmt: skip
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
