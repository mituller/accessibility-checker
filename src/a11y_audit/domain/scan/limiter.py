"""The shared limits on scans: a minute and a day (research R6, ADR-0008; data-model.md ScanLimiter; FR-014, FR-014a).

One record holds the start times of recent scans and a count for the current UTC day. Before a scan, the limiter
drops times older than 60 seconds, resets the count if the day has changed, and adds the new scan only if fewer than
`ScanLimits.scans_per_minute` remain in the window and fewer than `ScanLimits.scans_per_day` have started today.
Hosted, the record is one DynamoDB item written with a condition on its version number, so two copies of the function
can't both take the last place; a lost race retries once. If DynamoDB can't be reached the scan is refused
(`limit_unavailable`): failing open could run up cost.
"""

import os
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal, Protocol

from a11y_audit.domain.scan.limits import LIMITS

WINDOW_SECONDS = 60.0
TABLE_ENV = "A11Y_SCAN_LIMIT_TABLE"
_KEY = {"pk": {"S": "scan-starts"}}
# The item outlives the end of its UTC day a little, then DynamoDB's expiry removes it. It must not expire sooner,
# or the day's count would start again.
_EXPIRY_SECONDS = 600
_DAY_SECONDS = 86_400

# What `try_start` decided: the scan may start, or the minute's limit or the day's limit is reached.
Admission = Literal["started", "busy", "daily_limit"]


class LimitUnavailable(Exception):
    """The limit's store couldn't be read or written; the scan must not run."""


class ScanLimiter(Protocol):
    def try_start(self, now: float) -> Admission:
        """Count a scan starting at `now` (epoch seconds) and return "started", or say which limit is reached."""
        ...


def _recent(starts: list[float], now: float) -> list[float]:
    return [t for t in starts if now - WINDOW_SECONDS < t <= now]


def utc_day(now: float) -> str:
    """The UTC calendar day of `now`, as YYYY-MM-DD."""
    return datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%d")


def _next_midnight(now: float) -> int:
    return (int(now) // _DAY_SECONDS + 1) * _DAY_SECONDS


def _decide(starts: list[float], today_count: int, per_minute: int, per_day: int) -> Admission:
    if today_count >= per_day:
        return "daily_limit"
    if len(starts) >= per_minute:
        return "busy"
    return "started"


class MemoryLimiter:
    """The same limit kept in memory, for stdio, local HTTP and tests."""

    def __init__(self, per_minute: int = LIMITS.scans_per_minute, per_day: int = LIMITS.scans_per_day) -> None:
        self.per_minute = per_minute
        self.per_day = per_day
        self._starts: list[float] = []
        self._day = ""
        self._day_count = 0
        self._lock = threading.Lock()

    def try_start(self, now: float) -> Admission:
        with self._lock:
            self._starts = _recent(self._starts, now)
            if self._day != utc_day(now):
                self._day, self._day_count = utc_day(now), 0
            decision = _decide(self._starts, self._day_count, self.per_minute, self.per_day)
            if decision == "started":
                self._starts.append(now)
                self._day_count += 1
            return decision


def _error_code(exc: BaseException) -> str | None:
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        error = response.get("Error")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if isinstance(error, dict):
            code = error.get("Code")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            return code if isinstance(code, str) else None
    return None


class DynamoLimiter:
    """The limit in one DynamoDB item. `client` is a boto3 DynamoDB client (only GetItem and PutItem are used)."""

    def __init__(
        self, client: Any, table: str, per_minute: int = LIMITS.scans_per_minute, per_day: int = LIMITS.scans_per_day
    ) -> None:
        self.client = client
        self.table = table
        self.per_minute = per_minute
        self.per_day = per_day

    def try_start(self, now: float) -> Admission:
        for _attempt in range(2):
            outcome = self._attempt(now)
            if outcome is not None:
                return outcome
        # Lost the race twice: other scans are starting right now, so treat the service as busy.
        return "busy"

    def _attempt(self, now: float) -> Admission | None:
        today = utc_day(now)
        try:
            got = self.client.get_item(TableName=self.table, Key=_KEY, ConsistentRead=True)
            item = got.get("Item")
            if item:
                version = int(item["version"]["N"])
                starts = [float(v) for v in item.get("starts", {}).get("NS", [])]
                same_day = item.get("day", {}).get("S") == today
                day_count = int(item.get("day_count", {}).get("N", "0")) if same_day else 0
            else:
                version, starts, day_count = 0, [], 0
        except Exception as exc:
            raise LimitUnavailable(f"scan limit couldn't be read ({type(exc).__name__})") from exc
        starts = _recent(starts, now)
        decision = _decide(starts, day_count, self.per_minute, self.per_day)
        if decision != "started":
            return decision
        starts.append(now)
        new_item: dict[str, Any] = {
            **_KEY,
            "version": {"N": str(version + 1)},
            "starts": {"NS": sorted({str(Decimal(repr(t))) for t in starts})},
            "day": {"S": today},
            "day_count": {"N": str(day_count + 1)},
            "expires": {"N": str(_next_midnight(now) + _EXPIRY_SECONDS)},
        }
        condition: dict[str, Any] = (
            {"ConditionExpression": "#v = :v", "ExpressionAttributeNames": {"#v": "version"},
             "ExpressionAttributeValues": {":v": {"N": str(version)}}}
            if version
            else {"ConditionExpression": "attribute_not_exists(pk)"}
        )  # fmt: skip
        try:
            self.client.put_item(TableName=self.table, Item=new_item, **condition)
        except Exception as exc:
            if _error_code(exc) == "ConditionalCheckFailedException":
                return None
            raise LimitUnavailable(f"scan limit couldn't be written ({type(exc).__name__})") from exc
        return "started"


def limiter_from_env(env: dict[str, str] | None = None, client_factory: Callable[[], Any] | None = None) -> ScanLimiter:
    """`DynamoLimiter` when `A11Y_SCAN_LIMIT_TABLE` is set (hosted), otherwise `MemoryLimiter`."""
    table = (env if env is not None else os.environ).get(TABLE_ENV, "").strip()
    if not table:
        return MemoryLimiter()
    if client_factory is not None:
        return DynamoLimiter(client_factory(), table)
    import boto3  # pyright: ignore[reportMissingTypeStubs] - only the hosted service needs it

    client: Any = boto3.client("dynamodb")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return DynamoLimiter(client, table)
