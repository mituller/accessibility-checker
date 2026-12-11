"""Fixed service limits (data-model.md `ServiceLimits`). Changing a value needs a new or amended ADR."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ServiceLimits:
    # ADR-0002, FR-003: shared rate and burst for all callers. 0/0 when offline (FR-011, research R11).
    rate_per_second: int
    burst: int
    # ADR-0002 (amended), FR-004: equals the burst, so Lambda never refuses a request API Gateway let through.
    reserved_concurrency: int
    # FR-010 (at most 30 s): the function stops itself just before the 29-second integration timeout.
    lambda_timeout_s: int = 28
    integration_timeout_s: int = 29  # CDK allows 50 ms to 29 s for HTTP API integrations
    # Feature 002 research R3: CPU scales with memory. Feature 004 (ADR-0007): Chromium needs 2048 MB to load and
    # scan a page inside the 25-second budget.
    memory_mb: int = 2048
    # FR-013.
    log_retention_days: int = 30
    # ADR-0002, FR-005: monthly budget, with an early warning at $1 actual spend (cost review).
    budget_usd: int = 5
    budget_early_actual_usd: int = 1
    # FR-014: one or more server errors in an hour; more than 1,000 requests in an hour; certificate expiring.
    error_alarm_threshold: int = 1
    error_alarm_period_s: int = 3600
    traffic_alarm_requests_per_hour: int = 1000
    cert_expiry_alarm_days: int = 14


ONLINE = ServiceLimits(rate_per_second=1, burst=10, reserved_concurrency=10)
OFFLINE = ServiceLimits(rate_per_second=0, burst=0, reserved_concurrency=0)


def limits_for(service_online: bool) -> ServiceLimits:
    return ONLINE if service_online else OFFLINE
