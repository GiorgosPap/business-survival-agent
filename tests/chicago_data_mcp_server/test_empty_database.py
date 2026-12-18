"""Before the licence data is loaded (#17) the database holds no Business: every tool and the resource must say so, not crash."""

import pytest
from mcp.server.mcpserver.exceptions import ResourceError

from contracts import QUERY_CONTEXT_META_KEY

from chicago_data_mcp.config import Settings
from chicago_data_mcp.mcp_result import ToolFailure
from chicago_data_mcp.query_context import NO_DATA_LOADED, bind_query_context
from chicago_data_mcp.server import build_app

from .conftest import qc


class EmptyDatabase:
    async def fetch(self, sql, params=()):
        assert "latest_data_date()" in sql
        return [{"latest": None}]


async def test_a_call_on_an_empty_database_is_invalid_argument_naming_the_cause():
    meta = {QUERY_CONTEXT_META_KEY: qc().model_dump(mode="json")}

    with pytest.raises(ToolFailure) as raised:
        await bind_query_context(EmptyDatabase(), meta)

    assert raised.value.error.code == "INVALID_ARGUMENT"
    assert raised.value.error.message == NO_DATA_LOADED


async def test_the_latest_data_date_resource_on_an_empty_database_names_the_cause():
    app = build_app(Settings(), db=EmptyDatabase())

    with pytest.raises(ResourceError, match=NO_DATA_LOADED):
        await app.read_resource("meta://latest_data_date")
