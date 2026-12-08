import asyncio
import os
import socket
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
import uvicorn

from contracts import QueryContext

from chicago_data_mcp.config import Settings
from chicago_data_mcp.server import build_app
from harness.mcp import McpServers

from .fake_geocoder import serve_fake_geocoder

SQL_DIR = Path(__file__).resolve().parents[2] / "chicago_data_mcp" / "sql"
ADMIN_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:devpass@127.0.0.1:55432/chicago")
EARLY_AS_OF = date(2025, 6, 30)
LATEST_DATA_DATE = date(2026, 1, 1)


def qc(as_of: date = EARLY_AS_OF) -> QueryContext:
    return QueryContext(as_of=as_of, run_id="r1")


def _as_role(url: str, user: str, password: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, f"{user}:{password}@{parts.hostname}:{parts.port}", parts.path, "", ""))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def readonly_database_url() -> str:
    """Resets the schema and loads the fixtures (#28 Testing Decisions), once per test session."""
    with psycopg.connect(ADMIN_DATABASE_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")
        for name in ("schema.sql", "fixtures.sql", "grants.sql"):
            conn.execute((SQL_DIR / name).read_text())
    return _as_role(ADMIN_DATABASE_URL, "app_readonly", "app_readonly")


@pytest.fixture
async def chicago_data_mcp(readonly_database_url):
    """The real chicago-data-mcp server, over real streamable HTTP, against the seeded Postgres."""
    async with serve_fake_geocoder() as geocoder_base_url:
        settings = Settings(database_url=readonly_database_url, geocoder_base_url=geocoder_base_url)
        app = build_app(settings)
        http_app = app.streamable_http_app()
        port = _free_port()
        config = uvicorn.Config(http_app, host="127.0.0.1", port=port, log_level="warning", lifespan="on")
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve())
        while not server.started:
            if task.done():
                task.result()
            await asyncio.sleep(0.01)
        try:
            yield McpServers({"chicago-data-mcp": f"http://127.0.0.1:{port}/mcp"})
        finally:
            server.should_exit = True
            await task


async def call_without_query_context(servers: McpServers, tool: str, args: dict):
    """Bypasses `McpServers.call`, which always attaches a QueryContext, to prove a server rejects a bare call."""
    client = servers._clients["chicago-data-mcp"]
    async with client:
        return await client.call_tool_mcp(tool, args, meta={})
