"""Reads which SQL files the compose `postgres` service runs on first start, so tests seed the same way."""

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
INITDB_DIR = "/docker-entrypoint-initdb.d/"


def _source_and_target(volume: str | dict) -> tuple[str, str]:
    if isinstance(volume, dict):
        return volume["source"], volume["target"]
    source, target, *_mode = volume.split(":")
    return source, target


def compose_init_sql_files(*compose_files: Path) -> list[Path]:
    """In run order: the entrypoint sorts by name, and a later compose file overrides an earlier mount."""
    mounts = {}
    for compose_file in compose_files:
        service = yaml.safe_load(compose_file.read_text())["services"]["postgres"]
        for volume in service.get("volumes", []):
            source, target = _source_and_target(volume)
            if target.startswith(INITDB_DIR):
                mounts[target] = (compose_file.parent / source).resolve()
    return [mounts[target] for target in sorted(mounts)]
