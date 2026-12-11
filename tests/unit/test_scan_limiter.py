"""T013: the shared limits of scans a minute and a day (research R6, ADR-0008; FR-014, FR-014a)."""

from typing import Any

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from a11y_audit.domain.scan.limiter import (
    DynamoLimiter,
    LimitUnavailable,
    MemoryLimiter,
    ScanLimiter,
    limiter_from_env,
    utc_day,
)
from a11y_audit.domain.scan.limits import LIMITS


class FakeDynamo:
    """A one-table stand-in for the DynamoDB client: GetItem and PutItem with the two conditions the limiter uses."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.calls: list[str] = []
        self.fail: Exception | None = None
        self.interfere: int = 0  # PutItems to lose to a "concurrent" writer

    def get_item(self, *, TableName: str, Key: dict[str, Any], ConsistentRead: bool) -> dict[str, Any]:
        self.calls.append("get")
        assert ConsistentRead
        if self.fail:
            raise self.fail
        item = self.items.get(Key["pk"]["S"])
        return {"Item": item} if item else {}

    def put_item(self, *, TableName: str, Item: dict[str, Any], ConditionExpression: str, **kw: Any) -> None:
        self.calls.append("put")
        if self.fail:
            raise self.fail
        key = Item["pk"]["S"]
        current = self.items.get(key)
        if self.interfere:
            self.interfere -= 1
            ok = False
        elif ConditionExpression == "attribute_not_exists(pk)":
            ok = current is None
        else:
            ok = current is not None and current["version"] == kw["ExpressionAttributeValues"][":v"]
        if not ok:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
        self.items[key] = Item


def dynamo(fake: FakeDynamo) -> DynamoLimiter:
    return DynamoLimiter(fake, "scan-limit")


# 2026-12-11T00:00:00Z, so the tests can cross a UTC midnight on purpose.
DAY = 1_796_947_200.0


@pytest.fixture(params=["memory", "dynamo"])
def limiter(request: pytest.FixtureRequest) -> ScanLimiter:
    return MemoryLimiter() if request.param == "memory" else dynamo(FakeDynamo())


def small(kind: str, per_minute: int, per_day: int) -> ScanLimiter:
    if kind == "memory":
        return MemoryLimiter(per_minute=per_minute, per_day=per_day)
    return DynamoLimiter(FakeDynamo(), "scan-limit", per_minute=per_minute, per_day=per_day)


def test_utc_day() -> None:
    assert utc_day(DAY) == "2026-12-11"
    assert utc_day(DAY - 0.001) == "2026-12-10"


def test_ten_a_minute_then_busy(limiter: ScanLimiter) -> None:
    assert LIMITS.scans_per_minute == 10
    assert all(limiter.try_start(DAY + i) == "started" for i in range(10))
    assert limiter.try_start(DAY + 10) == "busy"


def test_rolling_window_drops_old_starts(limiter: ScanLimiter) -> None:
    for i in range(10):
        assert limiter.try_start(DAY + i) == "started"
    assert limiter.try_start(DAY + 59.9) == "busy"
    # The first start is now more than 60 seconds old.
    assert limiter.try_start(DAY + 60) == "started"
    assert limiter.try_start(DAY + 60.5) == "busy"
    assert limiter.try_start(DAY + 61) == "started"


def test_refusals_dont_count(limiter: ScanLimiter) -> None:
    for i in range(10):
        limiter.try_start(DAY + i)
    for _ in range(5):
        assert limiter.try_start(DAY + 30) == "busy"
    assert limiter.try_start(DAY + 60) == "started"


def test_hundred_a_day_then_daily_limit(limiter: ScanLimiter) -> None:
    assert LIMITS.scans_per_day == 100
    # 10 scans every 61 seconds stays under the minute's limit; the 101st scan of the day is refused.
    for i in range(100):
        assert limiter.try_start(DAY + (i // 10) * 61 + i % 10) == "started", i
    assert limiter.try_start(DAY + 3600) == "daily_limit"
    assert limiter.try_start(DAY + 86_399) == "daily_limit"


@pytest.mark.parametrize("kind", ["memory", "dynamo"])
def test_daily_count_resets_at_utc_midnight(kind: str) -> None:
    limiter = small(kind, per_minute=10, per_day=3)
    for i in range(3):
        assert limiter.try_start(DAY - 100 + i) == "started"
    assert limiter.try_start(DAY - 1) == "daily_limit"
    assert limiter.try_start(DAY) == "started"


@pytest.mark.parametrize("kind", ["memory", "dynamo"])
def test_daily_limit_wins_over_busy_and_refusals_dont_count(kind: str) -> None:
    limiter = small(kind, per_minute=2, per_day=2)
    assert limiter.try_start(DAY + 1) == "started"
    assert limiter.try_start(DAY + 2) == "started"
    # Both limits are reached; the day's is the one worth telling people about.
    assert limiter.try_start(DAY + 3) == "daily_limit"
    assert limiter.try_start(DAY + 100) == "daily_limit"


def test_lost_race_is_retried_once() -> None:
    fake = FakeDynamo()
    limiter = dynamo(fake)
    assert limiter.try_start(DAY + 1) == "started"
    fake.interfere = 1
    fake.calls.clear()
    assert limiter.try_start(DAY + 2) == "started"
    assert fake.calls == ["get", "put", "get", "put"]


def test_two_lost_races_mean_busy() -> None:
    fake = FakeDynamo()
    fake.interfere = 2
    assert dynamo(fake).try_start(DAY + 1) == "busy"
    assert fake.calls == ["get", "put", "get", "put"]


@pytest.mark.parametrize(
    "error",
    [
        EndpointConnectionError(endpoint_url="https://dynamodb"),
        ClientError({"Error": {"Code": "AccessDeniedException"}}, "GetItem"),
    ],
)
def test_store_error_is_limit_unavailable(error: Exception) -> None:
    fake = FakeDynamo()
    fake.fail = error
    with pytest.raises(LimitUnavailable):
        dynamo(fake).try_start(1.0)


def test_item_has_version_day_count_and_expiry() -> None:
    fake = FakeDynamo()
    limiter = dynamo(fake)
    limiter.try_start(DAY + 100.0)
    limiter.try_start(DAY + 101.5)
    item = fake.items["scan-starts"]
    assert item["version"] == {"N": "2"}
    assert sorted(float(v) - DAY for v in item["starts"]["NS"]) == [100.0, 101.5]
    assert (item["day"], item["day_count"]) == ({"S": "2026-12-11"}, {"N": "2"})
    # It must outlive its day, or DynamoDB's expiry would reset the day's count early.
    assert int(item["expires"]["N"]) > DAY + 86_400


def test_item_from_before_the_daily_limit_is_read_as_a_new_day() -> None:
    fake = FakeDynamo()
    fake.items["scan-starts"] = {"pk": {"S": "scan-starts"}, "version": {"N": "7"}, "starts": {"NS": ["1"]},
                                 "expires": {"N": "601"}}  # fmt: skip
    assert dynamo(fake).try_start(DAY) == "started"
    assert fake.items["scan-starts"]["day_count"] == {"N": "1"}


def test_from_env() -> None:
    assert isinstance(limiter_from_env({}), MemoryLimiter)
    fake = FakeDynamo()
    chosen = limiter_from_env({"A11Y_SCAN_LIMIT_TABLE": "t"}, client_factory=lambda: fake)
    assert isinstance(chosen, DynamoLimiter)
    assert chosen.table == "t"
