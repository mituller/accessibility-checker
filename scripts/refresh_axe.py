"""Vendor axe-core into src/a11y_audit/data/axe/ (feature 004, research R2).

Downloads the pinned axe-core release from the npm registry, checks the tarball against the registry's SHA-512
integrity value, and writes:

- axe.min.js: the engine, injected into pages by the scanner;
- rules.json: every rule's id, tags, help text and help URL, from `axe.getRules()` run in Chromium;
- LICENSE-axe-core.txt: the package's licence (MPL-2.0);
- manifest.json: source URL, version, licence, retrieval date and the SHA-256 of axe.min.js and rules.json.

Run with `uv run python scripts/refresh_axe.py`, then review and commit the changes. Needs network access and
Chromium for Playwright (`uv run playwright install --only-shell chromium`).
"""

import base64
import datetime as dt
import hashlib
import io
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

VERSION = "4.14.1"
PACKAGE_URL = f"https://registry.npmjs.org/axe-core/{VERSION}"
OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "a11y_audit" / "data" / "axe"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "a11y-audit refresh_axe"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def download() -> tuple[bytes, str, str]:
    """The release tarball, its URL and its licence id, after checking the registry's integrity value."""
    meta = json.loads(fetch(PACKAGE_URL))
    tarball_url: str = meta["dist"]["tarball"]
    algorithm, expected = meta["dist"]["integrity"].split("-", 1)
    if algorithm != "sha512":
        raise SystemExit(f"Unexpected integrity algorithm {algorithm!r}")
    if not tarball_url.startswith("https://registry.npmjs.org/"):
        raise SystemExit(f"Unexpected tarball URL {tarball_url!r}")
    tarball = fetch(tarball_url)
    actual = base64.b64encode(hashlib.sha512(tarball).digest()).decode()
    if actual != expected:
        raise SystemExit("The axe-core tarball doesn't match the registry's integrity value")
    return tarball, tarball_url, meta["license"]


def extract(tarball: bytes, name: str) -> bytes:
    with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as archive:
        member = archive.extractfile(f"package/{name}")
        if member is None:
            raise SystemExit(f"{name} is missing from the tarball")
        return member.read()


def rules_of(axe_source: str) -> list[dict[str, object]]:
    """axe.getRules(), run in a blank Chromium page with no network access."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content("<!doctype html><title>axe rules</title>")
            page.add_script_tag(content=axe_source)
            # `enabled` is whether axe runs the rule by default; getRules() doesn't report it, so it is read from
            # axe's rule objects. Rules that are off by default (deprecated, experimental) never test anything.
            rules = page.evaluate(
                "() => { const on = Object.fromEntries(axe._audit.rules.map(r => [r.id, r.enabled !== false]));"
                " return axe.getRules().map(r => ({id: r.ruleId, enabled: on[r.ruleId], tags: r.tags,"
                " help: r.help, description: r.description, help_url: r.helpUrl})); }"
            )
        finally:
            browser.close()
    return sorted(rules, key=lambda rule: str(rule["id"]))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    tarball, tarball_url, license_id = download()
    axe_js = extract(tarball, "axe.min.js")
    licence = extract(tarball, "LICENSE")
    rules = rules_of(axe_js.decode("utf-8"))
    rules_json = (json.dumps(rules, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "axe.min.js").write_bytes(axe_js)
    (OUT_DIR / "rules.json").write_bytes(rules_json)
    (OUT_DIR / "LICENSE-axe-core.txt").write_bytes(licence)
    manifest = {
        "name": "axe-core",
        "version": VERSION,
        "source_url": tarball_url,
        "homepage": "https://github.com/dequelabs/axe-core",
        "license": license_id,
        "retrieved": dt.date.today().isoformat(),
        "axe_sha256": sha256(axe_js),
        "rules_sha256": sha256(rules_json),
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"axe-core {VERSION}: {len(rules)} rules, axe.min.js {len(axe_js):,} bytes ({license_id}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
