import json
from datetime import date

from fakes import (
    CAFE_SITE,
    ScriptedChatModel,
    explanation,
    reply,
    resolve_location_result,
    score_openings_result,
    scored_planned_opening,
    tool_call,
)
from harness import Limits

AS_OF = date(2025, 6, 30)
REFUSAL = explanation(kind="refusal", headline="I could not score that site")
FIRST = "Would a café survive at 1200 N Milwaukee Ave?"
FOLLOW_UP = "What about a restaurant here instead?"
RESTAURANT = {"openings": [{"location": CAFE_SITE, "category": "restaurants"}]}


def first_turn() -> list:
    return [
        tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c1"),
        tool_call("score_openings", {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}, "c2"),
        reply(),
        explanation(headline="A café here is likely to survive", refs=[{"tool_result": "tr_02", "path": "/openings/0/p"}]),
    ]


def follow_up_turn(**kw) -> list:
    kw.setdefault("refs", [{"tool_result": "tr_03", "path": "/openings/0/p"}])
    return [tool_call("score_openings", RESTAURANT, "c3"), reply(), explanation(headline="A restaurant fares worse", **kw)]


def script_servers(chicago_data_mcp, models_mcp) -> None:
    chicago_data_mcp.reply("resolve_location", resolve_location_result())
    models_mcp.reply(
        "score_openings",
        score_openings_result(scored_planned_opening()),
        score_openings_result(scored_planned_opening(category="restaurants", p=0.41)),
    )


async def test_a_follow_up_reuses_the_earlier_site_without_looking_it_up_again(
    make_harness, chicago_data_mcp, models_mcp
):
    script_servers(chicago_data_mcp, models_mcp)
    harness = make_harness(ScriptedChatModel.of(*first_turn(), *follow_up_turn()))

    first = await harness.run(FIRST, as_of=AS_OF, thread_id="t1")
    second = await harness.run(FOLLOW_UP, as_of=AS_OF, thread_id="t1")

    assert len(chicago_data_mcp.calls) == 1
    assert [e.tool for e in second.tool_call_records] == ["score_openings"]
    assert second.tool_call_records[0].ok
    assert second.answer.prediction.category == "restaurants"
    assert second.answer.prediction.location == CAFE_SITE
    assert (first.thread_id, second.thread_id) == ("t1", "t1")
    assert first.run_id != second.run_id


async def test_a_follow_up_sees_the_earlier_answer_but_not_its_raw_tool_results(
    make_harness, chicago_data_mcp, models_mcp
):
    script_servers(chicago_data_mcp, models_mcp)
    model = ScriptedChatModel.of(*first_turn(), *follow_up_turn())
    harness = make_harness(model)

    await harness.run(FIRST, as_of=AS_OF, thread_id="t1")
    await harness.run(FOLLOW_UP, as_of=AS_OF, thread_id="t1")

    turn_2 = model.calls[4]["messages"]
    shown = json.dumps(turn_2, default=str, ensure_ascii=False)
    assert "A café here is likely to survive" in shown
    assert "0.612" in shown
    assert FOLLOW_UP in shown
    assert "17031241300" not in shown
    assert [m["type"] for m in turn_2].count("tool") == 0


async def test_a_follow_up_never_sees_the_earlier_runs_query_context(make_harness, chicago_data_mcp, models_mcp):
    script_servers(chicago_data_mcp, models_mcp)
    model = ScriptedChatModel.of(*first_turn(), *follow_up_turn())
    harness = make_harness(model)

    first = await harness.run(FIRST, as_of=AS_OF, thread_id="t1")
    await harness.run(FOLLOW_UP, as_of=AS_OF, thread_id="t1")

    shown = json.dumps(model.calls[4]["messages"], default=str, ensure_ascii=False)
    assert "A café here is likely to survive" in shown
    assert AS_OF.isoformat() not in shown
    assert first.run_id not in shown


async def test_budgets_count_per_run_not_per_conversation(make_harness, chicago_data_mcp, models_mcp):
    script_servers(chicago_data_mcp, models_mcp)
    harness = make_harness(ScriptedChatModel.of(*first_turn(), *follow_up_turn()), limits=Limits(tool_calls=2))

    first = await harness.run(FIRST, as_of=AS_OF, thread_id="t1")
    second = await harness.run(FOLLOW_UP, as_of=AS_OF, thread_id="t1")

    assert (first.failure, second.failure) == (None, None)
    assert (first.usage.tool_calls, second.usage.tool_calls) == (2, 1)


async def test_a_follow_up_claim_citing_an_earlier_runs_result_is_an_invalid_answer(
    make_harness, chicago_data_mcp, models_mcp
):
    script_servers(chicago_data_mcp, models_mcp)
    turn_1_score = [{"tool_result": "tr_02", "path": "/openings/0/p"}]
    harness = make_harness(ScriptedChatModel.of(*first_turn(), *follow_up_turn(refs=turn_1_score)))

    await harness.run(FIRST, as_of=AS_OF, thread_id="t1")
    second = await harness.run(FOLLOW_UP, as_of=AS_OF, thread_id="t1")

    assert second.answer is None
    assert second.failure.reason == "invalid_answer"
    assert any("tr_02" in d for d in second.failure.detail)


async def test_a_run_without_a_thread_id_starts_a_new_conversation(make_harness, chicago_data_mcp, models_mcp):
    script_servers(chicago_data_mcp, models_mcp)
    model = ScriptedChatModel.of(*first_turn(), tool_call("score_openings", RESTAURANT, "c3"), reply(), REFUSAL)
    harness = make_harness(model)

    first = await harness.run(FIRST, as_of=AS_OF)
    second = await harness.run(FOLLOW_UP, as_of=AS_OF)

    assert first.thread_id != second.thread_id
    assert "A café here is likely to survive" not in json.dumps(model.calls[4]["messages"], ensure_ascii=False)
    assert second.tool_call_records[0].error_code == "INVALID_ARGUMENT"
    assert len(models_mcp.calls) == 1


async def test_a_follow_up_with_two_calls_cannot_cite_the_earlier_runs_tr_02(
    make_harness, chicago_data_mcp, models_mcp
):
    script_servers(chicago_data_mcp, models_mcp)
    turn_1_score = [{"tool_result": "tr_02", "path": "/openings/0/p"}]
    turn_2 = [
        tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c3"),
        tool_call("score_openings", RESTAURANT, "c4"),
        reply(),
        explanation(headline="A restaurant fares worse", refs=turn_1_score),
    ]
    harness = make_harness(ScriptedChatModel.of(*first_turn(), *turn_2))

    await harness.run(FIRST, as_of=AS_OF, thread_id="t1")
    second = await harness.run(FOLLOW_UP, as_of=AS_OF, thread_id="t1")

    assert [e.id for e in second.tool_call_records] == ["tr_03", "tr_04"]
    assert second.answer is None
    assert second.failure.reason == "invalid_answer"
    assert any("tr_02" in d for d in second.failure.detail)


async def test_a_run_without_a_thread_id_keeps_nothing_after_it_ends(make_harness, chicago_data_mcp, models_mcp):
    script_servers(chicago_data_mcp, models_mcp)
    model = ScriptedChatModel.of(*first_turn(), tool_call("score_openings", RESTAURANT, "c3"), reply(), REFUSAL)
    harness = make_harness(model)

    first = await harness.run(FIRST, as_of=AS_OF)
    second = await harness.run(FOLLOW_UP, as_of=AS_OF, thread_id=first.thread_id)

    assert "A café here is likely to survive" not in json.dumps(model.calls[4]["messages"], ensure_ascii=False)
    assert [e.id for e in second.tool_call_records] == ["tr_01"]
    assert second.tool_call_records[0].error_code == "INVALID_ARGUMENT"
