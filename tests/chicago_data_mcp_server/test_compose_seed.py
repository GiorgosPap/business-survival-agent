"""The compose stack seeds Postgres from the same SQL files, in the same order, that these tests load."""

from .compose_seed import REPO_ROOT, compose_init_sql_files


def test_the_base_stack_starts_with_an_empty_real_schema():
    files = compose_init_sql_files(REPO_ROOT / "docker-compose.yml")

    assert [f.name for f in files] == ["schema.sql", "grants.sql", "lockdown.sql"]


def test_the_fixtures_override_seeds_the_fixture_dataset_before_the_lockdown():
    files = compose_init_sql_files(REPO_ROOT / "docker-compose.yml", REPO_ROOT / "docker-compose.fixtures.yml")

    assert [f.name for f in files] == ["schema.sql", "grants.sql", "stub_as_of.sql", "fixtures.sql", "lockdown.sql"]


def test_a_read_only_mount_and_the_long_volume_syntax_are_both_read(tmp_path):
    compose_file = tmp_path / "docker-compose.yml"
    compose_file.write_text(
        """
services:
  postgres:
    volumes:
      - ./b.sql:/docker-entrypoint-initdb.d/02_b.sql:ro
      - type: bind
        source: ./a.sql
        target: /docker-entrypoint-initdb.d/01_a.sql
      - pgdata:/var/lib/postgresql/data
"""
    )

    assert compose_init_sql_files(compose_file) == [tmp_path / "a.sql", tmp_path / "b.sql"]
