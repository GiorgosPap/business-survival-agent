"""The contract-test helper runs the real server as its own OS process and stops it afterwards."""

import os

from mcp_server_process import serve_mcp_server

from .conftest import chicago_data_mcp_launch


async def test_the_server_runs_in_its_own_process_and_answers_over_mcp(chicago_data_mcp):
    assert chicago_data_mcp.pid != os.getpid()
    assert await chicago_data_mcp.contract_version()


def test_the_server_process_is_stopped_when_the_helper_exits(readonly_database_url):
    with chicago_data_mcp_launch(readonly_database_url) as (command, env, port):
        with serve_mcp_server(command, env, port) as server:
            process = server.process
    assert process.poll() is not None
