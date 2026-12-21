from datetime import date

from contracts import CONTRACT_VERSION, LATEST_DATA_DATE_URI

from .conftest import LATEST_DATA_DATE


async def test_the_server_reports_its_contract_version(chicago_data_mcp):
    assert await chicago_data_mcp.contract_version() == CONTRACT_VERSION


def test_the_schema_has_postgis(conn):
    [row] = conn.execute("SELECT postgis_lib_version() AS version").fetchall()

    assert row["version"].startswith("3.")


async def test_the_latest_data_date_resource_reads_the_newest_recording_date(chicago_data_mcp):
    text = await chicago_data_mcp.read_resource_text(LATEST_DATA_DATE_URI)

    assert date.fromisoformat(text.strip()) == LATEST_DATA_DATE
