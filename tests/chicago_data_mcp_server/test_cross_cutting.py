from datetime import date

import pytest

from contracts import CONTRACT_VERSION, LATEST_DATA_DATE_URI, QueryContext

from .conftest import LATEST_DATA_DATE
from .fake_geocoder import IN_CHICAGO_ADDRESS


async def test_the_server_reports_its_contract_version(chicago_data_mcp):
    assert await chicago_data_mcp.contract_version() == CONTRACT_VERSION


def test_the_schema_has_postgis(conn):
    [row] = conn.execute("SELECT postgis_lib_version() AS version").fetchall()

    assert row["version"].startswith("3.")


async def test_the_latest_data_date_resource_reads_the_newest_recording_date(chicago_data_mcp):
    text = await chicago_data_mcp.read_resource_text(LATEST_DATA_DATE_URI)

    assert date.fromisoformat(text.strip()) == LATEST_DATA_DATE


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("resolve_location", {"address": IN_CHICAGO_ADDRESS}),
        ("resolve_area", {"name_or_number": "22"}),
        ("find_business", {"name_query": "Blue Door"}),
        ("street_history", {"street": "W DIVISION ST", "from_number": 1500, "to_number": 1600}),
    ],
)
async def test_a_call_with_a_malformed_query_context_is_rejected(chicago_data_mcp, tool, args):
    no_run_id = QueryContext.model_construct(as_of=LATEST_DATA_DATE)

    ok, payload = await chicago_data_mcp.call(tool, args, no_run_id)

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
