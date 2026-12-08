from datetime import date

import pytest

from fakes import ScriptedChatModel, explanation, reply, resolve_location_result, score_openings_result, tool_call
from fakes.evidentrace import BrokenShipper, InMemoryShipper
from harness.comparators import claim_figures
from harness.evidentrace import NullShipper, default_shipper

AS_OF = date(2025, 6, 30)
QUESTION = "Would a café survive here?"
SCORE_CAFE = {"openings": [{"location": "8f2664c1a4d1a1a", "category": "cafes"}]}
P = {"tool_result": "tr_02", "path": "/openings/0/p"}
AVERAGE = {"tool_result": "tr_02", "path": "/openings/0/category_average/value"}


@pytest.fixture(autouse=True)
def stub_results(chicago_data_mcp, models_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())
    models_mcp.reply("score_openings", score_openings_result())


def script(*claims: dict) -> ScriptedChatModel:
    return ScriptedChatModel.of(
        tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c0"),
        tool_call("score_openings", SCORE_CAFE),
        reply(),
        explanation(headline="Likely to survive", refs=[P], claims=list(claims)),
    )


async def test_a_run_ships_one_trace_with_its_tool_calls_and_cited_values(make_harness):
    shipper = InMemoryShipper()

    result = await make_harness(script({"text": "About 61%, 3 points above average.", "refs": [P, AVERAGE]}), evidentrace=lambda: shipper).run(
        QUESTION, as_of=AS_OF
    )

    [trace] = shipper.traces
    assert (trace["run_id"], trace["thread_id"], trace["question"]) == (result.run_id, result.thread_id, QUESTION)
    assert [c["tool"] for c in trace["tool_calls"]] == ["resolve_location", "score_openings"]
    assert trace["claims"] == [
        {"text": "Likely to survive", "facts": [0.612]},
        {"text": "About 61%, 3 points above average.", "facts": [0.612, 0.58]},
    ]


@pytest.mark.parametrize(("text", "passes"), [("About 61%.", True), ("About 62%.", False)])
async def test_the_answer_is_the_same_whether_the_check_passes_or_fails(make_harness, text, passes):
    shipper = InMemoryShipper()

    result = await make_harness(script({"text": text, "refs": [P]}), evidentrace=lambda: shipper).run(QUESTION, as_of=AS_OF)

    assert claim_figures.match(shipper.traces[0]["claims"])[0] is passes
    assert result.failure is None
    assert [c.text for c in result.answer.explanation.claims] == [text]
    assert result.answer.prediction.p == 0.612


async def test_a_couldnt_finish_run_is_shipped_with_its_reason_and_no_claims(make_harness):
    shipper = InMemoryShipper()

    result = await make_harness(
        ScriptedChatModel.of(tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c0"), reply(), explanation(headline=" ")),
        evidentrace=lambda: shipper,
    ).run(QUESTION, as_of=AS_OF)

    [trace] = shipper.traces
    assert result.failure.reason == "invalid_answer"
    assert trace["outcome"] == "invalid_answer"
    assert trace["claims"] == []


async def test_a_failing_export_never_fails_the_run(make_harness):
    result = await make_harness(script(), evidentrace=BrokenShipper).run(QUESTION, as_of=AS_OF)

    assert result.answer is not None


@pytest.mark.parametrize(("enabled", "shipped"), [("false", 0), ("true", 1)])
async def test_evidentrace_enabled_false_sends_nothing(make_harness, monkeypatch, enabled, shipped):
    monkeypatch.setenv("EVIDENTRACE_ENABLED", enabled)
    shipper = InMemoryShipper()

    result = await make_harness(script(), evidentrace=lambda: default_shipper(lambda: shipper)).run(QUESTION, as_of=AS_OF)

    assert len(shipper.traces) == shipped
    assert result.answer is not None


async def test_no_shipper_is_wired_by_default(make_harness):
    assert isinstance(default_shipper(), NullShipper)
