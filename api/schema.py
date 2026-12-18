"""Writes the JSON Schema of the event stream, the Answer and the tool contracts, for generated TS types.

    uv run python -m api.schema [out_dir]    (default: contracts/schema)
"""

import json
import sys
from pathlib import Path

from pydantic import TypeAdapter

from contracts import CONTRACT_VERSION, TOOLS, Event, QueryContext, ToolError
from harness import Answer

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "contracts" / "schema"


def event_schema() -> dict:
    # contracts/ cannot import the Harness, so AnswerEvent.answer is a plain dict in Python; the schema names its real shape.
    schema = TypeAdapter(Event).json_schema()
    answer = Answer.model_json_schema()
    defs = schema["$defs"]
    clashes = defs.keys() & answer.get("$defs", {}).keys()
    assert not clashes, f"event and Answer schemas both define {clashes}"
    defs.update(answer.pop("$defs", {}))
    defs["Answer"] = answer
    field = defs["AnswerEvent"]["properties"]["answer"]
    defs["AnswerEvent"]["properties"]["answer"] = {"$ref": "#/$defs/Answer", "description": field["description"]}
    return schema


def tools_schema() -> dict:
    """Every tool's args and result, the QueryContext and the error payload (#28), for `places-mcp`'s TS types."""
    return {
        "contract_version": CONTRACT_VERSION,
        "tools": {
            name: {
                "description_version": spec.description_version,
                "args": spec.args.model_json_schema(),
                "result": spec.result.model_json_schema(),
            }
            for name, spec in TOOLS.items()
        },
        "query_context": QueryContext.model_json_schema(),
        "error": ToolError.model_json_schema(),
    }


SCHEMAS = {
    "event.schema.json": event_schema(),
    "answer.schema.json": Answer.model_json_schema(),
    "tools.schema.json": tools_schema(),
}


def render(schema: dict) -> str:
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def write(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, schema in SCHEMAS.items():
        (out_dir / name).write_text(render(schema))


if __name__ == "__main__":
    write(Path(sys.argv[1]) if len(sys.argv) > 1 else SCHEMA_DIR)
