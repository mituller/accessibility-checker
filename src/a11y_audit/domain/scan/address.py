"""Which addresses may be scanned (specs/004-wcag-url-scan/data-model.md ScanRequest.url, ScanTarget,
AddressCheck; research R3; FR-011).

A host is refused if any of its addresses isn't globally routable: loopback, private ranges, link-local (including
the cloud metadata address 169.254.169.254), carrier-grade NAT, multicast, reserved, and IPv6 forms that embed
such an IPv4 address. Checking every address means a name with one public and one private answer is refused.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from a11y_audit.domain.models import InputError
from a11y_audit.domain.scan.limits import MAX_URL_CHARS

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
WcagVersion = Literal["2.0", "2.1", "2.2"]
ScanLevel = Literal["A", "AA"]
RefusalReason = Literal["private_address", "not_http", "bad_port", "does_not_resolve"]

# Resolves a host name to its IP addresses (as strings). Raises OSError when the name doesn't resolve.
Resolver = Callable[[str, int], Awaitable[list[str]]]

_NAT64 = ipaddress.IPv6Network("64:ff9b::/96")
EMPTY_URL_MESSAGE = "Enter the address of a web page to scan, such as https://example.com."
LONG_URL_MESSAGE = f"The address is too long. Enter at most {MAX_URL_CHARS:,} characters."


class InvalidAddress(ValueError):
    """The text isn't an http or https address with a host (reason `invalid_address`)."""


@dataclass(frozen=True, slots=True)
class ScanTarget:
    """data-model.md ScanTarget: `wcag_version` "2.0", "2.1" or "2.2"; `level` "A" or "AA" (AA includes A)."""

    wcag_version: WcagVersion = "2.2"
    level: ScanLevel = "AA"

    def levels(self) -> frozenset[str]:
        return frozenset({"A"}) if self.level == "A" else frozenset({"A", "AA"})


def normalize_url(text: str) -> str:
    """data-model.md ScanRequest.url: trimmed, 1 to 2,000 code points, `https://` added when there is no scheme,
    http or https only, with a host. Raises InputError for empty or too-long text, InvalidAddress otherwise."""
    url = text.strip()
    if not url:
        raise InputError(EMPTY_URL_MESSAGE)
    if len(url) > MAX_URL_CHARS:
        raise InputError(LONG_URL_MESSAGE)
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urlsplit(url)
        port = parts.port  # raises ValueError for a bad port
    except ValueError as exc:
        raise InvalidAddress(str(exc)) from exc
    if parts.scheme.lower() not in ("http", "https"):
        raise InvalidAddress(f"scheme {parts.scheme!r}")
    host = parts.hostname
    if not host or any(ch.isspace() for ch in url):
        raise InvalidAddress("no host")
    del port
    return urlunsplit((parts.scheme.lower(), parts.netloc, parts.path or "/", parts.query, ""))


def host_and_port(url: str) -> tuple[str, int]:
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    return host, port


def is_public(ip: IPAddress) -> bool:
    """True only for globally routable addresses, looking inside IPv6 forms that carry an IPv4 address."""
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = ip.ipv4_mapped or ip.sixtofour
        if ip in _NAT64:
            embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if embedded is not None and not is_public(embedded):
            return False
        if ip.teredo is not None:
            return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved and not ip.is_unspecified


@dataclass(frozen=True, slots=True)
class AddressPolicy:
    """Which addresses and ports a scan may reach. Production uses PUBLIC_ONLY. Tests, and the dev-only
    `--allow-loopback-scans` flag, use LOOPBACK_ALLOWED to scan pages served on this machine; no setting or
    environment variable selects it."""

    allow_loopback: bool = False
    ports: frozenset[int] | None = frozenset({80, 443})

    def allows_ip(self, ip: IPAddress) -> bool:
        return is_public(ip) or (self.allow_loopback and ip.is_loopback)

    def allows_port(self, port: int) -> bool:
        return self.ports is None or port in self.ports


PUBLIC_ONLY = AddressPolicy()
LOOPBACK_ALLOWED = AddressPolicy(allow_loopback=True, ports=None)


@dataclass(frozen=True, slots=True)
class AddressCheck:
    """data-model.md AddressCheck: allowed, with the addresses to connect to, or refused with a reason."""

    allowed: bool
    reason: RefusalReason | None = None
    addresses: tuple[str, ...] = ()


async def system_resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


async def check_host(host: str, port: int, *, policy: AddressPolicy, resolver: Resolver) -> AddressCheck:
    """Check a host before connecting. An IP literal is checked as is; a name is resolved and every address
    checked."""
    if not policy.allows_port(port):
        return AddressCheck(False, "bad_port")
    host = host.strip("[]")
    try:
        literal: IPAddress | None = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        candidates = [str(literal)]
    else:
        try:
            candidates = await resolver(host, port)
        except OSError:
            return AddressCheck(False, "does_not_resolve")
        if not candidates:
            return AddressCheck(False, "does_not_resolve")
    addresses: list[str] = []
    for text in candidates:
        try:
            ip = ipaddress.ip_address(text.split("%", 1)[0])
        except ValueError:
            return AddressCheck(False, "private_address")
        if not policy.allows_ip(ip):
            return AddressCheck(False, "private_address")
        addresses.append(str(ip))
    return AddressCheck(True, None, tuple(addresses))
