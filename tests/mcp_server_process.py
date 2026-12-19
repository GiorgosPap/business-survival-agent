"""Contract-test helper for any of our MCP servers (#28): the real server, as its own OS process.

It talks to the server only through the official `mcp` client, over streamable HTTP, the same way
the agent does, so a test cannot reach into the server's Python objects.
"""

import contextlib
import json
import os
import socket
import subprocess
import tempfile
import time
from collections.abc import AsyncIterator, Iterator, Mapping
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from contracts import QUERY_CONTEXT_META_KEY, QueryContext


class ServerDidNotStart(RuntimeError):
    pass


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class McpServerProcess:
    def __init__(self, process: subprocess.Popen, url: str) -> None:
        self.process = process
        self.url = url

    @property
    def pid(self) -> int:
        return self.process.pid

    @contextlib.asynccontextmanager
    async def _session(self) -> AsyncIterator[tuple[ClientSession, Any]]:
        async with streamable_http_client(self.url) as (read, write), ClientSession(read, write) as session:
            yield session, await session.initialize()

    async def contract_version(self) -> str:
        """#28 publishes the contract version as the server version in the MCP handshake."""
        async with self._session() as (_, init):
            return init.server_info.version

    async def read_resource_text(self, uri: str) -> str:
        async with self._session() as (session, _):
            result = await session.read_resource(uri)
        return result.contents[0].text

    async def call(self, tool: str, args: dict, query: QueryContext | None) -> tuple[bool, dict[str, Any]]:
        """Returns (ok, payload). `query=None` sends no QueryContext, to prove the server rejects that."""
        meta = {QUERY_CONTEXT_META_KEY: query.model_dump(mode="json")} if query is not None else None
        async with self._session() as (session, _):
            result = await session.call_tool(tool, args, meta=meta)
        payload = result.structured_content
        if payload is None:
            payload = json.loads(result.content[0].text)
        return not result.is_error, payload


def _wait_until_listening(process: subprocess.Popen, port: int, stderr, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            stderr.seek(0)
            raise ServerDidNotStart(f"exited with {process.returncode}: {stderr.read()}")
        with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), timeout=0.2):
            return
        time.sleep(0.05)
    raise ServerDidNotStart(f"not listening on port {port} after {timeout}s")


@contextlib.contextmanager
def serve_mcp_server(
    command: list[str], env: Mapping[str, str], port: int, path: str = "/mcp", startup_timeout: float = 30.0
) -> Iterator[McpServerProcess]:
    """Starts `command` with `env` added to ours, waits until it listens on `port`, and stops it on exit."""
    # A file, not a pipe: nobody reads stderr while the server runs, and a full pipe would block it.
    with tempfile.TemporaryFile("w+") as stderr:
        process = subprocess.Popen(command, env={**os.environ, **env}, stdout=subprocess.DEVNULL, stderr=stderr)
        try:
            _wait_until_listening(process, port, stderr, startup_timeout)
            yield McpServerProcess(process, f"http://127.0.0.1:{port}{path}")
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
