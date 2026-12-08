"""Writes the JSON Schema of the event stream and the Answer, for the UI's generated TS types.

    uv run python -m api.schema [out_dir]    (default: contracts/schema)
"""

import json
import sys
from pathlib import Path

from pydantic import TypeAdapter

from contracts import Event
from harness import Answer

SCHEMAS = {
    "event.schema.json": TypeAdapter(Event).json_schema(),
    "answer.schema.json": Answer.model_json_schema(),
}


def write(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, schema in SCHEMAS.items():
        (out_dir / name).write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    write(Path(sys.argv[1] if len(sys.argv) > 1 else "contracts/schema"))
