"""Finished work on disk, so an overnight eval that stops goes on where it was."""

import hashlib
import json
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

CACHE_DIR = Path(__file__).parent / "cache"


class Store[T: BaseModel]:
    """One JSONL file per eval set, stage and `settings`: another prompt or model starts a new file.

    `None` is kept too: it means the model's reply did not parse.
    """

    def __init__(self, set_name: str, stage: str, model: type[T], settings: Any) -> None:
        self._name = f"{set_name} {stage}"
        fingerprint = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:8]
        self._path = CACHE_DIR / set_name / f"{stage}-{fingerprint}.jsonl"
        self._model = model

    def read(self) -> dict[str, T | None]:
        if not self._path.exists():
            return {}
        rows = map(json.loads, self._path.read_text().splitlines())
        return {row["key"]: row["value"] and self._model.model_validate(row["value"]) for row in rows}

    async def fill(self, keys: Iterable[str], work: Callable[[str], Awaitable[T | None]]) -> dict[str, T | None]:
        """Does the work for each key that has none yet, one at a time, and returns the results of `keys`."""
        keys = list(keys)
        done = self.read()
        todo = [key for key in keys if key not in done]
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a") as f:
            for n, key in enumerate(todo, start=len(keys) - len(todo) + 1):
                done[key] = value = await work(key)
                f.write(json.dumps({"key": key, "value": value and value.model_dump(mode="json")}) + "\n")
                f.flush()
                print(f"{self._name}: {n}/{len(keys)}", flush=True)
        return {key: done[key] for key in keys}
