"""The scan's egress proxy (research R3, ADR-0007; FR-011, FR-012, CR-007).

Chromium sends every request through this proxy, loopback included. For each connection the proxy resolves the
host itself, refuses it unless every address is allowed, connects to the address it checked (so a second DNS
answer can't change it), and counts bytes in both directions against the scan's limit. Redirects are new requests,
so they're checked again. HTTPS arrives as `CONNECT host:443`; plain HTTP as absolute-form requests.
"""

import asyncio
import contextlib
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from a11y_audit.domain.scan.address import AddressPolicy, RefusalReason, Resolver, check_host

_MAX_HEADER_BYTES = 32_768
_HOP_BY_HOP = {"proxy-connection", "proxy-authorization", "keep-alive", "te", "trailer"}


@dataclass(slots=True)
class Refusal:
    host: str
    reason: RefusalReason | None


@dataclass(slots=True)
class ProxyStats:
    bytes: int = 0
    exceeded: bool = False
    refusals: list[Refusal] = field(default_factory=list[Refusal])
    connect_failures: list[str] = field(default_factory=list[str])

    def refused(self, host: str) -> Refusal | None:
        host = host.lower().strip("[]")
        return next((r for r in self.refusals if r.host == host), None)


class EgressProxy:
    def __init__(self, *, policy: AddressPolicy, resolver: Resolver, max_bytes: int) -> None:
        self._policy = policy
        self._resolver = resolver
        self._max_bytes = max_bytes
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self.stats = ProxyStats()

    @property
    def port(self) -> int:
        if self._server is None:
            raise RuntimeError("The proxy isn't running")
        return int(self._server.sockets[0].getsockname()[1])

    async def start(self) -> int:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        return self.port

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
        for writer in list(self._writers):
            writer.close()
        for task in list(self._tasks):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._server is not None:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._server.wait_closed(), 2)
        self._server = None

    async def __aenter__(self) -> "EgressProxy":
        await self.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    # --- connections -------------------------------------------------------------------------------------------

    def _track(self, writer: asyncio.StreamWriter) -> None:
        self._writers.add(writer)

    def _count(self, n: int) -> bool:
        """Add n bytes; False (and close everything) once the scan is over its limit."""
        self.stats.bytes += n
        if self.stats.bytes > self._max_bytes:
            if not self.stats.exceeded:
                self.stats.exceeded = True
                for writer in list(self._writers):
                    writer.close()
            return False
        return True

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._tasks.add(task)
        self._track(writer)
        try:
            await self._serve(reader, writer)
        except (ConnectionError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError):
            pass
        finally:
            writer.close()
            self._writers.discard(writer)
            if task is not None:
                self._tasks.discard(task)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await reader.readuntil(b"\r\n\r\n")
        if len(head) > _MAX_HEADER_BYTES or self.stats.exceeded:
            return
        lines = head.decode("latin-1").split("\r\n")
        method, target, version = lines[0].split(" ", 2)
        headers = [line for line in lines[1:] if line]

        if method.upper() == "CONNECT":
            host, _, port_text = target.rpartition(":")
            port = int(port_text)
            upstream = await self._open(host, port, writer)
            if upstream is None:
                return
            up_reader, up_writer = upstream
            writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            await writer.drain()
            await self._pipe(reader, writer, up_reader, up_writer)
            return

        parts = urlsplit(target)
        if parts.scheme != "http" or not parts.hostname:
            await self._reply(writer, 400, "Bad Request")
            return
        upstream = await self._open(parts.hostname, parts.port or 80, writer)
        if upstream is None:
            return
        up_reader, up_writer = upstream
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        upgrade = any(h.lower().startswith("connection:") and "upgrade" in h.lower() for h in headers)
        kept = [h for h in headers if h.split(":", 1)[0].strip().lower() not in _HOP_BY_HOP | {"connection"}]
        # One request per upstream connection, so a reused browser connection can't reach a second host unchecked.
        kept.append("Connection: Upgrade" if upgrade else "Connection: close")
        request = f"{method} {path} {version}\r\n" + "".join(f"{h}\r\n" for h in kept) + "\r\n"
        data = request.encode("latin-1")
        if not self._count(len(data)):
            return
        up_writer.write(data)
        await up_writer.drain()
        await self._pipe(reader, writer, up_reader, up_writer)

    async def _open(
        self, host: str, port: int, writer: asyncio.StreamWriter
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter] | None:
        host = host.lower().strip("[]")
        check = await check_host(host, port, policy=self._policy, resolver=self._resolver)
        if not check.allowed:
            self.stats.refusals.append(Refusal(host, check.reason))
            await self._reply(writer, 403, "Forbidden")
            return None
        for address in check.addresses:
            try:
                up_reader, up_writer = await asyncio.wait_for(asyncio.open_connection(address, port), 10)
            except (OSError, TimeoutError):
                continue
            self._track(up_writer)
            return up_reader, up_writer
        self.stats.connect_failures.append(host)
        await self._reply(writer, 502, "Bad Gateway")
        return None

    async def _reply(self, writer: asyncio.StreamWriter, status: int, text: str) -> None:
        writer.write(f"HTTP/1.1 {status} {text}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
        with contextlib.suppress(ConnectionError):
            await writer.drain()

    async def _pipe(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        up_reader: asyncio.StreamReader,
        up_writer: asyncio.StreamWriter,
    ) -> None:
        async def copy(src: asyncio.StreamReader, dst: asyncio.StreamWriter) -> None:
            try:
                while chunk := await src.read(65_536):
                    if not self._count(len(chunk)):
                        break
                    dst.write(chunk)
                    await dst.drain()
            except (ConnectionError, OSError):
                pass
            finally:
                dst.close()

        try:
            await asyncio.gather(copy(reader, up_writer), copy(up_reader, writer))
        finally:
            up_writer.close()
            self._writers.discard(up_writer)
