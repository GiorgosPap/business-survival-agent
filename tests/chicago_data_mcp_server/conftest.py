import contextlib
import os
import sys
from collections.abc import Iterator
from datetime import date
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from psycopg.rows import dict_row

from contracts import QueryContext

from mcp_server_process import McpServerProcess, free_port, serve_mcp_server

from .compose_seed import REPO_ROOT, compose_init_sql_files
from .fake_geocoder import serve_fake_geocoder

ADMIN_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:devpass@127.0.0.1:55432/chicago")
EARLY_AS_OF = date(2025, 6, 30)
LATEST_DATA_DATE = date(2026, 1, 2)


def qc(as_of: date = EARLY_AS_OF) -> QueryContext:
    return QueryContext(as_of=as_of, run_id="r1")


def _as_role(url: str, user: str, password: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, f"{user}:{password}@{parts.hostname}:{parts.port}", parts.path, "", ""))


@contextlib.contextmanager
def chicago_data_mcp_launch(database_url: str) -> Iterator[tuple[list[str], dict[str, str], int]]:
    """How to start chicago-data-mcp as `docker compose` does, but against the test DB and a fake geocoder."""
    with serve_fake_geocoder() as geocoder_base_url:
        port = free_port()
        env = {
            "DATABASE_URL": database_url,
            "GEOCODER_BASE_URL": geocoder_base_url,
            "HOST": "127.0.0.1",
            "PORT": str(port),
        }
        yield [sys.executable, "-m", "chicago_data_mcp.main"], env, port


@pytest.fixture(scope="session")
def readonly_database_url() -> str:
    """Resets the schema and seeds it as `docker compose` with the fixtures override does, once per test session."""
    seed_files = compose_init_sql_files(REPO_ROOT / "docker-compose.yml", REPO_ROOT / "docker-compose.fixtures.yml")
    with psycopg.connect(ADMIN_DATABASE_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")
        for sql_file in seed_files:
            conn.execute(sql_file.read_text())
    return _as_role(ADMIN_DATABASE_URL, "app_readonly", "app_readonly")


@pytest.fixture
def admin_conn(readonly_database_url) -> Iterator[psycopg.Connection]:
    with psycopg.connect(ADMIN_DATABASE_URL, autocommit=True) as conn:
        yield conn


@pytest.fixture
def readonly_conn(readonly_database_url) -> Iterator[psycopg.Connection]:
    with psycopg.connect(readonly_database_url, autocommit=True, row_factory=dict_row) as conn:
        yield conn


@pytest.fixture(scope="session")
def chicago_data_mcp(readonly_database_url) -> Iterator[McpServerProcess]:
    """The real chicago-data-mcp server, its own process over real streamable HTTP, against the seeded Postgres."""
    with chicago_data_mcp_launch(readonly_database_url) as (command, env, port):
        with serve_mcp_server(command, env, port) as server:
            yield server
