"""T012: the scan's egress proxy (research R3, ADR-0007; FR-011, FR-012, SC-004)."""

import asyncio
from collections.abc import AsyncIterator

import pytest

from a11y_audit.domain.scan.address import LOOPBACK_ALLOWED, PUBLIC_ONLY, AddressPolicy
from a11y_audit.domain.scan.proxy import EgressProxy

pytestmark = pytest.mark.anyio


class Upstream:
    """A local server that records what it received and answers with a fixed body."""

    def __init__(self, body: bytes = b"hello") -> None:
        self.body = body
        self.received: list[bytes] = []
        self.connections = 0
        self.port = 0
        self._server: asyncio.Server | None = None

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        try:
            head = await reader.readuntil(b"\r\n\r\n")
        except (asyncio.IncompleteReadError, ConnectionError):
            writer.close()
            return
        self.received.append(head)
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(self.body) + self.body)
        await writer.drain()
        writer.close()

    async def __aenter__(self) -> "Upstream":
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self._server is not None
        self._server.close()


class Resolver:
    def __init__(self, answers: dict[str, list[list[str]]]) -> None:
        self.answers = answers
        self.calls: list[str] = []

    async def __call__(self, host: str, port: int) -> list[str]:
        self.calls.append(host)
        queue = self.answers.get(host)
        if not queue:
            raise OSError("not found")
        return queue.pop(0) if len(queue) > 1 else queue[0]


@pytest.fixture
async def upstream() -> AsyncIterator[Upstream]:
    async with Upstream() as server:
        yield server


async def proxy_with(policy: AddressPolicy, resolver: Resolver, max_bytes: int = 1_000_000) -> EgressProxy:
    proxy = EgressProxy(policy=policy, resolver=resolver, max_bytes=max_bytes)
    await proxy.start()
    return proxy


async def send(proxy: EgressProxy, data: bytes) -> bytes:
    reader, writer = await asyncio.open_connection("127.0.0.1", proxy.port)
    writer.write(data)
    await writer.drain()
    try:
        return await asyncio.wait_for(reader.read(), 5)
    finally:
        writer.close()


async def test_connect_tunnels_to_the_checked_address(upstream: Upstream) -> None:
    resolver = Resolver({"site.test": [["127.0.0.1"]]})
    proxy = await proxy_with(LOOPBACK_ALLOWED, resolver)
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", proxy.port)
        writer.write(f"CONNECT site.test:{upstream.port} HTTP/1.1\r\nHost: site.test\r\n\r\n".encode())
        await writer.drain()
        assert (await reader.readuntil(b"\r\n\r\n")).startswith(b"HTTP/1.1 200")
        writer.write(b"GET / HTTP/1.1\r\nHost: site.test\r\n\r\n")
        await writer.drain()
        answer = await asyncio.wait_for(reader.read(), 5)
        writer.close()
    finally:
        await proxy.close()
    assert answer.endswith(b"hello")
    assert proxy.stats.bytes > len(answer)


async def test_refused_host_gets_403_and_no_connection(upstream: Upstream) -> None:
    resolver = Resolver({"internal.test": [["127.0.0.1"]]})
    proxy = await proxy_with(PUBLIC_ONLY, resolver)
    try:
        answer = await send(proxy, b"CONNECT internal.test:443 HTTP/1.1\r\n\r\n")
        literal = await send(proxy, f"GET http://127.0.0.1:{upstream.port}/ HTTP/1.1\r\n\r\n".encode())
        metadata = await send(proxy, b"GET http://169.254.169.254/latest/meta-data/ HTTP/1.1\r\n\r\n")
    finally:
        await proxy.close()
    assert answer.startswith(b"HTTP/1.1 403")
    assert literal.startswith(b"HTTP/1.1 403")
    assert metadata.startswith(b"HTTP/1.1 403")
    assert upstream.connections == 0
    assert [r.host for r in proxy.stats.refusals] == ["internal.test", "127.0.0.1", "169.254.169.254"]
    assert proxy.stats.refused("internal.test") is not None


async def test_absolute_form_http_is_forwarded_in_origin_form(upstream: Upstream) -> None:
    resolver = Resolver({"site.test": [["127.0.0.1"]]})
    proxy = await proxy_with(LOOPBACK_ALLOWED, resolver)
    try:
        answer = await send(
            proxy,
            f"GET http://site.test:{upstream.port}/a?b=1 HTTP/1.1\r\nHost: site.test\r\n"
            "Proxy-Connection: keep-alive\r\n\r\n".encode(),
        )
    finally:
        await proxy.close()
    assert answer.endswith(b"hello")
    head = upstream.received[0].decode()
    assert head.startswith("GET /a?b=1 HTTP/1.1\r\n")
    assert "Proxy-Connection" not in head
    assert "Connection: close" in head


async def test_no_dns_rebinding(upstream: Upstream) -> None:
    """The proxy resolves once per connection and connects to that answer; a later answer can't redirect it."""
    resolver = Resolver({"rebind.test": [["127.0.0.1"], ["10.0.0.1"]]})
    proxy = await proxy_with(LOOPBACK_ALLOWED, resolver)
    try:
        answer = await send(proxy, f"GET http://rebind.test:{upstream.port}/ HTTP/1.1\r\n\r\n".encode())
    finally:
        await proxy.close()
    assert answer.endswith(b"hello")
    assert resolver.calls == ["rebind.test"]


async def test_size_limit_stops_everything() -> None:
    async with Upstream(body=b"x" * 50_000) as big:
        resolver = Resolver({"big.test": [["127.0.0.1"]]})
        proxy = await proxy_with(LOOPBACK_ALLOWED, resolver, max_bytes=10_000)
        try:
            answer = await send(proxy, f"GET http://big.test:{big.port}/ HTTP/1.1\r\n\r\n".encode())
        finally:
            await proxy.close()
    assert proxy.stats.exceeded
    assert len(answer) < 50_000


async def test_unreachable_host_gets_502() -> None:
    resolver = Resolver({"down.test": [["127.0.0.1"]]})
    proxy = await proxy_with(LOOPBACK_ALLOWED, resolver)
    try:
        # Nothing listens on port 1.
        answer = await send(proxy, b"GET http://down.test:1/ HTTP/1.1\r\n\r\n")
    finally:
        await proxy.close()
    assert answer.startswith(b"HTTP/1.1 502")
    assert proxy.stats.connect_failures == ["down.test"]


async def test_close_ends_open_tunnels(upstream: Upstream) -> None:
    resolver = Resolver({"site.test": [["127.0.0.1"]]})
    proxy = await proxy_with(LOOPBACK_ALLOWED, resolver)
    reader, writer = await asyncio.open_connection("127.0.0.1", proxy.port)
    writer.write(f"CONNECT site.test:{upstream.port} HTTP/1.1\r\n\r\n".encode())
    await writer.drain()
    await reader.readuntil(b"\r\n\r\n")
    await asyncio.wait_for(proxy.close(), 5)
    assert await asyncio.wait_for(reader.read(), 5) == b""
    writer.close()
