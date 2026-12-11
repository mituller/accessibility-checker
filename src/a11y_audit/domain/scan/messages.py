"""Fixed wording for every scan problem (specs/004-wcag-url-scan/data-model.md ScanErrorReason). Said in words,
with what to do next (FR-013, CR-001)."""

from typing import Literal

ScanOutcome = Literal["completed", "refused", "failed", "busy"]
ScanErrorReason = Literal[
    "invalid_address",
    "address_not_allowed",
    "unreachable",
    "error_status",
    "not_html",
    "too_large",
    "too_many_redirects",
    "timed_out",
    "engine_error",
    "limit_unavailable",
]

REFUSED_REASONS: frozenset[ScanErrorReason] = frozenset({"invalid_address", "address_not_allowed"})
# Problems on our side: counted as server errors in the metrics (contracts/scan_page.md).
SERVER_REASONS: frozenset[ScanErrorReason] = frozenset({"engine_error", "limit_unavailable"})

_MESSAGES: dict[ScanErrorReason, str] = {
    "invalid_address": (
        "That isn't a web address that can be scanned. Enter an address that starts with http:// or https://, "
        "on the usual port, such as https://example.com."
    ),
    "address_not_allowed": (
        "Private, internal and local addresses can't be scanned. Enter the address of a public web page."
    ),
    "unreachable": (
        "The site couldn't be reached: its name wasn't found, or it refused the connection. Check the address "
        "and try again."
    ),
    "error_status": "The site answered with an error (status {status}), so the page wasn't scanned.",
    "not_html": (
        "The address isn't a web page: it's a file such as a PDF, an image or a download. Only HTML pages can be "
        "scanned."
    ),
    "too_large": "The page loaded more than 10 MB, so the scan stopped. Try a smaller page.",
    "too_many_redirects": "The address redirected more than 5 times, so the scan stopped. Check the address.",
    "timed_out": "The page didn't load in time, so it wasn't scanned. Try again, or try a faster page.",
    "engine_error": "The scan failed because of a problem on our side. Try again in a minute.",
    "limit_unavailable": "The scan failed because of a problem on our side. Try again in a minute.",
}

BUSY_MESSAGE = "The scanner is busy: it allows 10 scans a minute for everyone. Try again in a few seconds."
DAILY_LIMIT_MESSAGE = (
    "The scanner has used today's 100 scans: it's a demo, with a daily limit for everyone. "
    "Try again tomorrow; the count resets at midnight UTC."
)
NOT_LOADED_FULLY = "The page didn't finish loading, so it was scanned as far as it had loaded."
NO_FAILURES_CAVEAT = "No automated failures doesn't mean the page meets WCAG."


def message_for(reason: ScanErrorReason, *, status: int | None = None) -> str:
    text = _MESSAGES[reason]
    return text.format(status=status) if reason == "error_status" else text
