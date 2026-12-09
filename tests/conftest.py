"""Shared fixtures: the in-memory MCP client (contract tests) and the anyio backend."""

from collections.abc import AsyncIterator

import pytest
from fastmcp import Client, FastMCP
from fastmcp.client.transports import FastMCPTransport

from a11y_audit.server.app import create_app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def app() -> FastMCP:
    return create_app()


@pytest.fixture
async def client(app: FastMCP) -> AsyncIterator[Client[FastMCPTransport]]:
    """In-memory MCP client. FastMCP 4 uses snake_case field names (e.g. `output_schema`)."""
    async with Client(app) as c:
        yield c
