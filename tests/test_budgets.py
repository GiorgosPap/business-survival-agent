from datetime import date

import pytest

from fakes import (
    CAFE_SITE,
    ScriptedChatModel,
    explanation,
    reply,
    resolve_location_result,
    score_openings_result,
    tool_call,
)
from harness import Limits
from harness.config import ROLES, RoleModel

AS_OF = date(2025, 6, 30)
SCORE_CAFE = {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}
RESOLVE_CAFE = {"address": "1200 N Milwaukee Ave"}
QUESTION = "Would a café survive here?"


@pytest.fixture(autouse=True)
def cafe_address(chicago_data_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())


class SteppingClock:
    """A fake clock that moves `step_s` seconds every time it is read."""

    def __init__(self, step_s: float) -> None:
        self.now = 0.0
        self.step_s = step_s

    def __call__(self) -> float:
        self.now += self.step_s
        return self.now


def looping_model(calls: int = 30, tokens_per_call: int = 15) -> ScriptedChatModel:
    """A model that resolves the café's address, then keeps asking for the same score and never writes an answer."""
    script = [tool_call("resolve_location", RESOLVE_CAFE, "c0")]
    script += [tool_call("score_openings", SCORE_CAFE, f"c{i}") for i in range(1, calls)]
    for message in script:
        message.usage_metadata = {"input_tokens": tokens_per_call, "output_tokens": 0, "total_tokens": tokens_per_call}
    return ScriptedChatModel.of(*script)


async def test_the_13th_tool_call_ends_the_run_as_tool_calls_with_no_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(looping_model()).run(QUESTION, as_of=AS_OF)

    assert result.answer is None
    assert result.failure.reason == "tool_calls"
    assert len(result.tool_call_records) == 12
    assert result.usage.tool_calls == 13


async def test_a_run_past_five_minutes_ends_as_time_with_no_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())
    events = []

    harness = make_harness(looping_model(), clock=SteppingClock(step_s=60))
    result = await harness.run(QUESTION, as_of=AS_OF, on_event=events.append)

    assert result.answer is None
    assert result.failure.reason == "time"
    # How often the harness reads the clock is not fixed, but every reading is a whole number of 60 s steps.
    assert result.failure.detail in {f"used {s}, limit 300" for s in range(360, 901, 60)}
    assert result.usage.wall_ms > 300_000
    assert result.usage.wall_ms % 60_000 == 0
    assert result.usage.tool_calls < 12
    assert (events[-1].type, events[-1].reason) == ("run_failed", "time")


async def test_a_run_past_100k_tokens_ends_as_tokens_with_no_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(looping_model(tokens_per_call=40_000)).run(QUESTION, as_of=AS_OF)

    assert result.answer is None
    assert result.failure.reason == "tokens"
    assert result.failure.detail == "used 120000, limit 100000"
    assert result.usage.tokens == 120_000
    assert len(result.tool_call_records) == 2


HOSTED = "anthropic:claude-test"


def every_role(model: str) -> dict[str, RoleModel]:
    return {role: RoleModel(model) for role in ROLES}


async def test_a_hosted_run_past_50_cents_ends_as_cost_with_no_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())
    priced = Limits(usd_per_mtok={HOSTED: 10.0})

    result = await make_harness(looping_model(tokens_per_call=20_000), limits=priced, models=every_role(HOSTED)).run(
        QUESTION, as_of=AS_OF
    )

    assert result.answer is None
    assert result.failure.reason == "cost"
    assert result.usage.cost_usd == pytest.approx(0.60, rel=1e-9)
    assert len(result.tool_call_records) == 2


async def test_an_ollama_model_costs_nothing_even_when_a_price_is_listed(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())
    local = "ollama:qwen-test"

    result = await make_harness(
        looping_model(tokens_per_call=20_000), limits=Limits(usd_per_mtok={local: 10.0}), models=every_role(local)
    ).run(QUESTION, as_of=AS_OF)

    assert result.failure.reason == "tokens"
    assert result.usage.cost_usd == 0.0


async def test_a_hosted_model_with_no_listed_price_costs_nothing(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(
        looping_model(tokens_per_call=40_000), limits=Limits(usd_per_mtok={}), models=every_role(HOSTED)
    ).run(QUESTION, as_of=AS_OF)

    assert result.failure.reason == "tokens"
    assert result.usage.cost_usd == 0.0
    assert result.usage.tool_calls == 3


async def test_a_finished_local_run_reports_its_usage_at_no_cost(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())
    model = ScriptedChatModel.of(
        tool_call("resolve_location", RESOLVE_CAFE, "c0"),
        tool_call("score_openings", SCORE_CAFE),
        reply(),
        explanation(refs=[{"tool_result": "tr_02", "path": "/openings/0/p"}]),
    )

    result = await make_harness(model, clock=SteppingClock(step_s=1)).run(QUESTION, as_of=AS_OF)

    assert result.failure is None
    assert (result.usage.tool_calls, result.usage.tokens, result.usage.cost_usd) == (2, 60, 0.0)
    assert result.usage.wall_ms > 0


async def test_a_call_the_harness_rejects_still_counts_as_a_tool_call(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())
    model = ScriptedChatModel.of(
        tool_call("score_openings", SCORE_CAFE, "c0"),
        tool_call("resolve_location", RESOLVE_CAFE, "c1"),
        tool_call("score_openings", SCORE_CAFE, "c2"),
        reply(),
        explanation(refs=[{"tool_result": "tr_03", "path": "/openings/0/p"}]),
    )

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    assert result.failure is None
    rejected, _, _ = result.tool_call_records
    assert (rejected.server, rejected.error_code) == ("harness", "INVALID_ARGUMENT")
    assert result.usage.tool_calls == 3
