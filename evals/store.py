"""Finished work on disk, so an overnight eval that stops goes on where it was."""

import hashlib
import json
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

CACHE_DIR = Path(__file__).parent / "cache"


MAX_FAILURES_IN_A_ROW = 3


class Unavailable(RuntimeError):
    """Several results in a row look like an outage, not like work."""


class Store[T: BaseModel]:
    """One JSONL file per eval set, stage and `settings`: another prompt or model starts a new file.

    `None` is kept too: it means the model's reply did not parse. A result that `looks_down` is kept only once a good
    one follows it, so an outage in the night stops the work and is not taken for its result.
    """

    def __init__(
        self, set_name: str, stage: str, model: type[T], settings: Any, looks_down: Callable[[T], bool] = lambda _: False
    ) -> None:
        self._name = f"{set_name} {stage}"
        fingerprint = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:8]
        self._path = CACHE_DIR / set_name / f"{stage}-{fingerprint}.jsonl"
        self._model = model
        self._looks_down = looks_down

    def read(self) -> dict[str, T | None]:
        rows = map(json.loads, self._whole_lines().splitlines())
        return {row["key"]: row["value"] and self._model.model_validate(row["value"]) for row in rows}

    def _whole_lines(self) -> str:
        """Without a last line that a crash cut off."""
        text = self._path.read_text() if self._path.exists() else ""
        return text[: text.rfind("\n") + 1]

    async def fill(self, keys: Iterable[str], work: Callable[[str], Awaitable[T | None]]) -> dict[str, T | None]:
        """Does the work for each key that has none yet, one at a time, and returns the results of `keys`."""
        keys = list(keys)
        done = self.read()
        todo = [key for key in keys if key not in done]
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if self._path.exists() and self._path.read_text() != (whole := self._whole_lines()):
            self._path.write_text(whole)
        held_back = ""
        in_a_row = 0
        with self._path.open("a") as f:
            for n, key in enumerate(todo, start=len(keys) - len(todo) + 1):
                done[key] = value = await work(key)
                held_back += json.dumps({"key": key, "value": value and value.model_dump(mode="json")}) + "\n"
                in_a_row = in_a_row + 1 if value and self._looks_down(value) else 0
                if in_a_row == MAX_FAILURES_IN_A_ROW:
                    raise Unavailable(f"{self._name}: {in_a_row} failures in a row, the last one: {value}")
                if not in_a_row:
                    f.write(held_back)
                    f.flush()
                    held_back = ""
                print(f"{self._name}: {n}/{len(keys)}", flush=True)
            f.write(held_back)
        return {key: done[key] for key in keys}
