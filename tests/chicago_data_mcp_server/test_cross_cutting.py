import psycopg
import pytest

from contracts import CONTRACT_VERSION

from .conftest import LATEST_DATA_DATE


async def test_the_server_reports_its_contract_version(chicago_data_mcp):
    versions = await chicago_data_mcp.contract_versions()

    assert versions == {"chicago-data-mcp": CONTRACT_VERSION}


async def test_the_read_only_role_cannot_select_a_raw_table(readonly_database_url):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with psycopg.connect(readonly_database_url, autocommit=True) as conn:
            conn.execute("SELECT * FROM businesses")


async def test_the_read_only_role_cannot_write(readonly_database_url):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with psycopg.connect(readonly_database_url, autocommit=True) as conn:
            conn.execute("DELETE FROM businesses")


async def test_the_read_only_role_can_execute_no_function_but_the_as_of_ones(readonly_database_url):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with psycopg.connect(readonly_database_url, autocommit=True) as conn:
            conn.execute("SELECT similarity('a', 'b')")


async def test_the_latest_data_date_resource_reads_the_newest_recording_date(chicago_data_mcp):
    assert await chicago_data_mcp.latest_data_date("chicago-data-mcp") == LATEST_DATA_DATE
