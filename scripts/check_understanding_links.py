"""Check that every Understanding link the server returns opens a W3C page (spec SC-003).

Run by hand before a release; CI does not run it, because tests must not need the network (FR-008):

    uv run python scripts/check_understanding_links.py
"""

import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from a11y_audit.domain.wcag_data import load_wcag

USER_AGENT = "a11y-audit-link-check/0.1"


def status_of(url: str) -> int | str:
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, TimeoutError) as exc:
        return f"error: {exc}"


def main() -> int:
    _, criteria = load_wcag()
    urls = [(sc.number, sc.understanding_url) for sc in criteria]
    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda item: status_of(item[1]), urls))
    failures = [(number, url, status) for (number, url), status in zip(urls, statuses, strict=True) if status != 200]
    for number, url, status in failures:
        print(f"Failed: {number} {url} returned {status}")
    print(f"Checked {len(urls)} Understanding links: {len(urls) - len(failures)} returned 200, {len(failures)} failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
