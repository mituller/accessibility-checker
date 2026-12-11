"""Record the page's test fixtures from real `scan_page` output (feature 004, T033).

Runs the real tool through the in-memory MCP client: real Chromium scans of the fixture pages in
tests/fixtures/scan_pages for the completed and most failed results, and fakes only where a real case can't be
staged (a crash, the limit store down, the scanner busy). Local addresses are replaced by example ones and the
time is fixed, so the files don't change between runs. Writes web/src/scan/fixtures/*.json.

    uv run python scripts/record_scan_fixtures.py
"""

import asyncio
import json
import re
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from fastmcp import Client  # noqa: E402

from a11y_audit.domain.scan.address import LOOPBACK_ALLOWED, PUBLIC_ONLY  # noqa: E402
from a11y_audit.domain.scan.browser import scan_url  # noqa: E402
from a11y_audit.domain.scan.limiter import Admission, LimitUnavailable, MemoryLimiter  # noqa: E402
from a11y_audit.domain.scan.limits import LIMITS  # noqa: E402
from a11y_audit.domain.scan.mapping import load_axe  # noqa: E402
from a11y_audit.domain.scan.scanner import Scanner  # noqa: E402
from a11y_audit.domain.wcag_data import load_wcag  # noqa: E402
from a11y_audit.server.app import create_app  # noqa: E402
from scan_site import fixture_site  # noqa: E402

OUT = ROOT / "web" / "src" / "scan" / "fixtures"
EXAMPLE_SITE = "https://shop.example"
EXAMPLE_OTHER = "https://widgets.example"
FIXED_TIME = "2026-12-11T15:04:05Z"
AXE = load_axe(load_wcag()[1])


class Never:
    def try_start(self, now: float) -> Admission:
        return "busy"


class Down:
    def try_start(self, now: float) -> Admission:
        raise LimitUnavailable("recording")


async def crash(url: str, **_: Any) -> Any:
    raise RuntimeError("recording a crash")


def scanner(**kw: Any) -> Scanner:
    return Scanner(axe=AXE, limiter=kw.pop("limiter", MemoryLimiter(per_minute=1000, per_day=1_000_000)), **kw)


async def call(s: Scanner, url: str, **args: str) -> dict[str, Any]:
    async with Client(create_app(scanner=s)) as client:
        result = await client.call_tool("scan_page", {"url": url, **args}, raise_on_error=False)
    assert isinstance(result.structured_content, dict), result.content
    return result.structured_content  # pyright: ignore[reportUnknownVariableType]


def anonymize(result: dict[str, Any], site: str) -> dict[str, Any]:
    port = site.rsplit(":", 1)[1]
    text = json.dumps(result)
    text = text.replace(site, EXAMPLE_SITE).replace(f"http://localhost:{port}", EXAMPLE_OTHER)
    text = re.sub(r'"scanned_at": "[^"]+"', f'"scanned_at": "{FIXED_TIME}"', text)
    return json.loads(text)


async def record() -> dict[str, dict[str, Any]]:
    loopback = scanner(policy=LOOPBACK_ALLOWED)
    slow = scanner(policy=LOOPBACK_ALLOWED, limits=replace(LIMITS, navigation_seconds=3.0))
    tiny = scanner(policy=LOOPBACK_ALLOWED, limits=replace(LIMITS, max_bytes=300))
    public = scanner(policy=PUBLIC_ONLY)
    with fixture_site() as site:
        cases: dict[str, tuple[Scanner, str, dict[str, str]]] = {
            "results": (loopback, f"{site}/lang-and-ids/index.html", {}),
            "results-many": (loopback, f"{site}/images/index.html", {"wcag_version": "2.1"}),
            "results-frames": (loopback, f"{site}/frames/index.html", {}),
            "results-level-a": (loopback, f"{site}/contrast/index.html", {"level": "A"}),
            "no-failures": (loopback, f"{site}/clean/index.html", {}),
            "not-loaded": (slow, f"{site}/not-loaded.html", {}),
            "refused-invalid-address": (public, "ftp://shop.example/", {}),
            "refused-address-not-allowed": (public, "http://10.0.0.1/", {}),
            "failed-unreachable": (public, "https://no-such-host.invalid/", {}),
            "failed-error-status": (loopback, f"{site}/missing", {}),
            "failed-not-html": (loopback, f"{site}/plain", {}),
            "failed-too-large": (tiny, f"{site}/clean/index.html", {}),
            "failed-too-many-redirects": (loopback, f"{site}/redirect/6", {}),
            "failed-timed-out": (slow, f"{site}/hang", {}),
            "failed-engine-error": (scanner(policy=LOOPBACK_ALLOWED, browse=crash), f"{site}/clean/index.html", {}),
            "failed-limit-unavailable": (scanner(policy=LOOPBACK_ALLOWED, limiter=Down()), f"{site}/", {}),
            "busy": (scanner(policy=LOOPBACK_ALLOWED, limiter=Never()), f"{site}/clean/index.html", {}),
        }
        recorded: dict[str, dict[str, Any]] = {}
        for name, (s, url, args) in cases.items():
            recorded[name] = anonymize(await call(s, url, **args), site)
            print(f"{name}: {recorded[name]['outcome']} {recorded[name]['reason']}")
    assert scan_url  # the real browser is used by every scanner above except the crash case
    return recorded


def main() -> None:
    recorded = asyncio.run(record())
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.json"):
        old.unlink()
    for name, result in recorded.items():
        (OUT / f"{name}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(recorded)} files to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
