"""T011: which addresses may be scanned (data-model.md ScanRequest.url, AddressCheck; research R3; FR-011, SC-004)."""

import pytest

from a11y_audit.domain.models import InputError
from a11y_audit.domain.scan.address import (
    LOOPBACK_ALLOWED,
    PUBLIC_ONLY,
    InvalidAddress,
    ScanTarget,
    check_host,
    normalize_url,
)

pytestmark = pytest.mark.anyio


def fake_resolver(answers: dict[str, list[str]]):
    async def resolve(host: str, port: int) -> list[str]:
        if host not in answers:
            raise OSError("name not found")
        return answers[host]

    return resolve


# --- ScanRequest.url --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("https://example.com", "https://example.com/"),
        ("  https://example.com/a?b=1#frag  ", "https://example.com/a?b=1"),
        ("example.com", "https://example.com/"),
        ("HTTP://Example.com/Path", "http://Example.com/Path"),
        ("http://example.com:8080/", "http://example.com:8080/"),
    ],
)
async def test_normalize(text: str, expected: str) -> None:
    assert normalize_url(text) == expected


@pytest.mark.parametrize("text", ["", "   ", "x" * 2001])
async def test_empty_or_too_long_is_input_error(text: str) -> None:
    with pytest.raises(InputError):
        normalize_url(text)


async def test_2000_code_points_allowed() -> None:
    url = "https://example.com/" + "é" * (2000 - len("https://example.com/"))
    assert normalize_url(url).startswith("https://example.com/")


@pytest.mark.parametrize(
    "text", ["ftp://example.com/", "file:///etc/passwd", "javascript:alert(1)", "https://", "http://exa mple.com"]
)
async def test_invalid_addresses(text: str) -> None:
    with pytest.raises(InvalidAddress):
        normalize_url(text)


async def test_target_levels() -> None:
    assert ScanTarget().wcag_version == "2.2"
    assert ScanTarget().levels() == {"A", "AA"}
    assert ScanTarget("2.0", "A").levels() == {"A"}


# --- AddressCheck ------------------------------------------------------------------------------------------------

BLOCKED = [
    "127.0.0.1",
    "127.9.9.9",
    "10.0.0.1",
    "172.16.0.1",
    "172.31.255.255",
    "192.168.1.1",
    "169.254.169.254",  # cloud metadata
    "169.254.1.1",
    "100.64.0.1",  # carrier-grade NAT
    "0.0.0.0",
    "224.0.0.1",  # multicast
    "240.0.0.1",  # reserved
    "255.255.255.255",
    "::1",
    "::",
    "fc00::1",  # unique local
    "fe80::1",  # link-local
    "ff02::1",  # multicast
    "::ffff:127.0.0.1",  # IPv4-mapped
    "::ffff:169.254.169.254",
    "64:ff9b::a00:1",  # NAT64 of 10.0.0.1
    "2002:a00:1::",  # 6to4 of 10.0.0.1
]


@pytest.mark.parametrize("ip", BLOCKED)
async def test_blocked_literals(ip: str) -> None:
    check = await check_host(ip, 443, policy=PUBLIC_ONLY, resolver=fake_resolver({}))
    assert not check.allowed
    assert check.reason == "private_address"


@pytest.mark.parametrize("ip", BLOCKED)
async def test_blocked_through_dns(ip: str) -> None:
    check = await check_host("evil.example", 443, policy=PUBLIC_ONLY, resolver=fake_resolver({"evil.example": [ip]}))
    assert check == check.__class__(False, "private_address")


async def test_public_allowed() -> None:
    resolver = fake_resolver({"example.com": ["93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c"]})
    check = await check_host("example.com", 443, policy=PUBLIC_ONLY, resolver=resolver)
    assert check.allowed
    assert check.addresses == ("93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c")


async def test_one_private_answer_refuses_the_name() -> None:
    resolver = fake_resolver({"mixed.example": ["93.184.215.14", "10.0.0.5"]})
    check = await check_host("mixed.example", 443, policy=PUBLIC_ONLY, resolver=resolver)
    assert check.reason == "private_address"


async def test_bracketed_ipv6_literal() -> None:
    check = await check_host("[::1]", 443, policy=PUBLIC_ONLY, resolver=fake_resolver({}))
    assert check.reason == "private_address"


@pytest.mark.parametrize("port", [22, 8080, 6379, 9001])
async def test_other_ports_refused(port: int) -> None:
    check = await check_host("93.184.215.14", port, policy=PUBLIC_ONLY, resolver=fake_resolver({}))
    assert check.reason == "bad_port"


async def test_names_that_dont_resolve() -> None:
    check = await check_host("nope.invalid", 443, policy=PUBLIC_ONLY, resolver=fake_resolver({}))
    assert check.reason == "does_not_resolve"
    empty = await check_host("empty.example", 443, policy=PUBLIC_ONLY, resolver=fake_resolver({"empty.example": []}))
    assert empty.reason == "does_not_resolve"


async def test_loopback_policy_is_only_for_tests() -> None:
    check = await check_host("127.0.0.1", 8123, policy=LOOPBACK_ALLOWED, resolver=fake_resolver({}))
    assert check.allowed
    still_private = await check_host("10.0.0.1", 80, policy=LOOPBACK_ALLOWED, resolver=fake_resolver({}))
    assert still_private.reason == "private_address"
