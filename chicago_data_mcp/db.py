"""The read-only connection pool. Every query goes through a `*_as_of` SQL function (#28, #35)."""

from collections.abc import Sequence
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


class Database:
    def __init__(self, dsn: str) -> None:
        self._pool = AsyncConnectionPool(dsn, open=False, kwargs={"row_factory": dict_row, "autocommit": True})

    async def open(self) -> None:
        await self._pool.open(wait=True)

    async def close(self) -> None:
        await self._pool.close()

    async def fetch(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        async with self._pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(sql, params)
            return await cur.fetchall()
