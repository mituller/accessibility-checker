"""Every limit a scan works within, in one place (specs/004-wcag-url-scan/data-model.md ScanLimits)."""

from dataclasses import dataclass

# data-model.md ScanRequest.url: 1 to 2,000 characters (code points) after trimming.
MAX_URL_CHARS = 2000


@dataclass(frozen=True, slots=True)
class ScanLimits:
    # FR-012, research R1: from the request's arrival, including any cold start.
    total_seconds: float = 25.0
    # Research R4: wait for `load`, then for the network to go quiet.
    navigation_seconds: float = 15.0
    settle_seconds: float = 2.0
    # FR-012: all bytes in both directions, across every connection the page opens.
    max_bytes: int = 10_000_000
    # Spec edge cases: redirects followed for the page itself.
    max_redirects: int = 5
    # Spec edge cases and FR-004: findings shown per criterion or best-practice check, and excerpt length.
    max_findings: int = 20
    max_excerpt_chars: int = 300
    # FR-014 (clarified 2026-12-11): shared by everyone, over a rolling 60 seconds.
    scans_per_minute: int = 10
    # FR-014a (2026-12-11): a demo, so a hard cap on scans a day, shared by everyone, per UTC calendar day. Caps the
    # worst-case function cost (research R6).
    scans_per_day: int = 100
    # Research R4: a desktop window.
    viewport: tuple[int, int] = (1280, 800)
    # Time kept back for running the checks and building the answer; less than this left after loading → timed out.
    min_check_seconds: float = 4.0


LIMITS = ScanLimits()
