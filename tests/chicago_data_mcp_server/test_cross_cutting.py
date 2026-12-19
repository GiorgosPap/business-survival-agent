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


NOT_A_SYSTEM_SCHEMA = r"n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema'"

THE_CALLABLE_FUNCTIONS = {
    "latest_data_date()",
    "resolve_area_as_of(text,date)",
    "community_area_for_tract_as_of(text,date)",
    "find_business_as_of(text,integer,date)",
    "stub_opening_outcome_as_of(text,date)",
    "stub_lookalike_pool_as_of(text,date)",
    "stub_rideshare_as_of(text,date)",
}


def test_the_read_only_role_can_read_no_table_in_any_schema(readonly_conn):
    rows = readonly_conn.execute(
        "SELECT n.nspname || '.' || c.relname AS name FROM pg_class c"
        " JOIN pg_namespace n ON n.oid = c.relnamespace"
        f" WHERE c.relkind IN ('r', 'v', 'm', 'p', 'f') AND {NOT_A_SYSTEM_SCHEMA}"
        " AND has_table_privilege(c.oid, 'SELECT')"
    ).fetchall()

    assert rows == []


def test_the_read_only_role_can_execute_no_function_but_the_as_of_ones(readonly_conn):
    rows = readonly_conn.execute(
        "SELECT p.oid::regprocedure::text AS name FROM pg_proc p"
        " JOIN pg_namespace n ON n.oid = p.pronamespace"
        f" WHERE {NOT_A_SYSTEM_SCHEMA} AND has_function_privilege(p.oid, 'EXECUTE')"
    ).fetchall()

    assert {row["name"] for row in rows} == THE_CALLABLE_FUNCTIONS


def test_public_can_execute_no_function_outside_the_system_schemas(readonly_conn):
    # app_readonly's own allow-list hides a PUBLIC grant on an allowed function; any future role would inherit it.
    rows = readonly_conn.execute(
        "SELECT p.oid::regprocedure::text AS name FROM pg_proc p"
        " JOIN pg_namespace n ON n.oid = p.pronamespace"
        f" WHERE {NOT_A_SYSTEM_SCHEMA} AND has_function_privilege('public', p.oid, 'EXECUTE')"
    ).fetchall()

    assert rows == []


async def test_the_latest_data_date_resource_reads_the_newest_recording_date(chicago_data_mcp):
    text = await chicago_data_mcp.read_resource_text(LATEST_DATA_DATE_URI)

    assert date.fromisoformat(text.strip()) == LATEST_DATA_DATE
