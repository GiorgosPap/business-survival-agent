"""The real API and harness on port 8000, with the tests' stub MCP servers and a scripted model.

Every question gets the same made-up café answer: `uv run python scripts/mock_api.py`.
"""

import asyncio
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import uvicorn
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from api import create_app
from fakes import (
    CAFE_SITE,
    ScriptedChatModel,
    StubServer,
    busyness_result,
    explanation,
    neighbourhood_result,
    reply,
    resolve_location_result,
    score_openings_result,
    serve,
    tool_call,
)
from harness import Config, Harness
from harness.evidentrace import NullShipper

PLAN = [
    ("resolve_location", {"address": "1200 N Milwaukee Ave"}),
    ("get_neighbourhood", {"location": CAFE_SITE, "category": "cafes"}),
    ("get_busyness", {"location": CAFE_SITE}),
    ("score_openings", {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}),
]


class MockModel(ScriptedChatModel):
    """Picks its next step from the messages, so one instance serves any number of Runs."""

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        await asyncio.sleep(0.8)
        if "structured_output_method" in kwargs:
            ids = [i for m in messages if isinstance(m, ToolMessage) for i in re.findall(r"tr_\d+", str(m.content))]
            msg = explanation(refs=[{"tool_result": ids[-1], "path": "/openings/0/p"}])
        else:
            last = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
            done = sum(isinstance(m, ToolMessage) for m in messages[last:])
            msg = tool_call(*PLAN[done], f"c{len(messages)}") if done < len(PLAN) else reply()
        return ChatResult(generations=[ChatGeneration(message=msg)])


async def main() -> None:
    chicago = StubServer("chicago-data-mcp", ("resolve_location", "get_neighbourhood"), latest_data_date="2025-03-31")
    places = StubServer("places-mcp", ("get_busyness",))
    models = StubServer("models-mcp", ("score_openings",))
    chicago.reply("resolve_location", resolve_location_result())
    chicago.reply("get_neighbourhood", neighbourhood_result())
    places.reply("get_busyness", busyness_result())
    models.reply("score_openings", score_openings_result())
    async with serve(chicago), serve(places), serve(models):
        servers = {s.name: s.url for s in (chicago, places, models)}
        config = Config(
            servers=servers,
            model_factory=lambda _: MockModel.of(),
            langfuse=lambda: None,
            evidentrace=NullShipper,
        )
        await uvicorn.Server(uvicorn.Config(create_app(Harness(config)), port=8000)).serve()


if __name__ == "__main__":
    asyncio.run(main())
