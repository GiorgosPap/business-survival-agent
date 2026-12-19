from datetime import date

import psycopg
import pytest

from contracts import CONTRACT_VERSION, LATEST_DATA_DATE_URI

from .conftest import LATEST_DATA_DATE


async def test_the_server_reports_its_contract_version(chicago_data_mcp):
    assert await chicago_data_mcp.contract_version() == CONTRACT_VERSION


def test_the_schema_has_postgis(admin_conn):
    [(version,)] = admin_conn.execute("SELECT postgis_lib_version()").fetchall()

    assert version.startswith("3.")


def test_the_read_only_role_cannot_select_a_raw_table(readonly_conn):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        readonly_conn.execute("SELECT * FROM businesses")


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO community_areas (id, name) VALUES (99, 'Nowhere')",
        "UPDATE businesses SET trading_name = 'x'",
        "DELETE FROM businesses",
        "CREATE TABLE intruder (id INT)",
        "DROP TABLE businesses",
    ],
)
def test_the_read_only_role_cannot_write_or_change_the_schema(readonly_conn, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        readonly_conn.execute(statement)


def test_the_read_only_role_can_execute_no_function_but_the_as_of_ones(readonly_conn):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        readonly_conn.execute("SELECT similarity('a', 'b')")


async def test_the_latest_data_date_resource_reads_the_newest_recording_date(chicago_data_mcp):
    text = await chicago_data_mcp.read_resource_text(LATEST_DATA_DATE_URI)

    assert date.fromisoformat(text.strip()) == LATEST_DATA_DATE
