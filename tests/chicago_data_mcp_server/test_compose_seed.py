"""The compose stack seeds Postgres from the same SQL files, in the same order, that these tests load."""

from .conftest import compose_init_sql_files


def test_the_base_stack_starts_with_an_empty_real_schema():
    assert [f.name for f in compose_init_sql_files("docker-compose.yml")] == ["schema.sql", "grants.sql"]


def test_the_fixtures_override_seeds_the_fixture_dataset_after_the_schema_and_grants():
    files = compose_init_sql_files("docker-compose.yml", "docker-compose.fixtures.yml")

    assert [f.name for f in files] == ["schema.sql", "grants.sql", "stub_as_of.sql", "fixtures.sql"]
