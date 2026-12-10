"""Check the shared limits on the live server (research R9; SC-003, FR-003, FR-004). Run by hand only.

Sends `--count` MCP `initialize` requests spread evenly over `--seconds`, reports how many succeeded, how many were
refused with 429 and how many got anything else, then waits and sends one more request.

Usage: uv run scripts/burst_check.py --url https://a11y.<domain>/mcp [--count 30] [--seconds 2]
Exit status: 0 when at most 13 requests succeeded, every other answer was 429, and the later request succeeded.
"""

import argparse
import asyncio
import sys
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

import httpx2

PROTOCOL_VERSION = "2025-06-18"
HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "MCP-Protocol-Version": PROTOCOL_VERSION,
}
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": PROTOCOL_VERSION,
        "capabilities": {},
        "clientInfo": {"name": "a11y-audit-burst-check", "version": "1"},
    },
}
# Burst 10 plus about 1 per second refilled while the burst is sent (ADR-0002); a little slack for timing.
# Burst 10 plus about 2 seconds of refill at 1 a second. API Gateway applies throttling on a best-effort basis, and
# the requests reach it over slightly more than 2 seconds, so 13 succeeded on every live run (SC-003).
MAX_SUCCEEDED = 13
REQUEST_TIMEOUT_S = 35
OTHER = "other"  # no HTTP answer at all (connection error, timeout)


@dataclass(frozen=True)
class BurstResult:
    statuses: Counter[int | str]
    later: int | str

    @property
    def succeeded(self) -> int:
        return self.statuses[200]

    @property
    def refused(self) -> int:
        return self.statuses[429]

    @property
    def unexpected(self) -> dict[int | str, int]:
        return {status: n for status, n in self.statuses.items() if status not in (200, 429)}

    def passed(self) -> bool:
        return self.succeeded <= MAX_SUCCEEDED and not self.unexpected and self.later == 200

    def report(self, count: int) -> list[str]:
        lines = [f"Of {count} requests, {self.succeeded} succeeded and {self.refused} were refused as too many (429)."]
        if self.unexpected:
            unexpected = sorted(self.unexpected.items(), key=str)
            described = ", ".join(f"{n} got {_describe(status)}" for status, n in unexpected)
            server_errors = sum(n for status, n in self.unexpected.items() if isinstance(status, int) and status >= 500)
            lines.append(f"Unexpected answers: {described}.")
            if server_errors:
                lines.append(f"{server_errors} server errors: the service failed instead of refusing (FR-004).")
        if self.succeeded > MAX_SUCCEEDED:
            lines.append(f"The limit was not enforced: more than {MAX_SUCCEEDED} requests succeeded.")
        lines.append(
            "The request sent after the pause succeeded."
            if self.later == 200
            else f"The request sent after the pause got {_describe(self.later)}, not success."
        )
        lines.append("Burst check passed." if self.passed() else "Burst check failed.")
        return lines


def _describe(status: int | str) -> str:
    return "no answer (connection error or timeout)" if status == OTHER else f"status {status}"


async def _send(client: httpx2.AsyncClient, url: str, delay: float) -> int | str:
    await asyncio.sleep(delay)
    try:
        response = await client.post(url, json=INITIALIZE, headers=HEADERS, timeout=REQUEST_TIMEOUT_S)
    except httpx2.HTTPError:
        return OTHER
    return response.status_code


async def burst(
    url: str,
    *,
    count: int = 30,
    seconds: float = 2,
    pause: float = 60,
    transport: httpx2.AsyncBaseTransport | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> BurstResult:
    spacing = seconds / count if count else 0
    async with httpx2.AsyncClient(transport=transport) as client:
        statuses = await asyncio.gather(*(_send(client, url, i * spacing) for i in range(count)))
        await sleep(pause)
        later = await _send(client, url, 0)
    return BurstResult(statuses=Counter(statuses), later=later)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="burst_check", description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--url", required=True, help="MCP endpoint, for example https://a11y.example.com/mcp")
    parser.add_argument("--count", type=int, default=30, help="requests in the burst (default 30)")
    parser.add_argument("--seconds", type=float, default=2, help="spread the burst over this many seconds (default 2)")
    parser.add_argument("--pause", type=float, default=60, help="seconds to wait before the last request (default 60)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, transport: httpx2.AsyncBaseTransport | None = None) -> int:
    args = parse_args(argv)
    print(f"Sending {args.count} requests over {args.seconds:g} seconds to {args.url}.")
    result = asyncio.run(burst(args.url, count=args.count, seconds=args.seconds, pause=args.pause, transport=transport))
    for line in result.report(args.count):
        print(line)
    return 0 if result.passed() else 1


if __name__ == "__main__":
    sys.exit(main())
