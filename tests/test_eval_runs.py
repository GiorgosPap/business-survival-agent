from datetime import date

import pytest

from contracts import QUERY_CONTEXT_META_KEY
from evals import EvalItem
from evals.runs import recording_harness, run_item
from fakes import (
    CAFE_SITE,
    ScriptedChatModel,
    explanation,
    reply,
    score_openings_result,
    scored_planned_opening,
    tool_call,
)
from harness import Config

ITEM = EvalItem(business_id="394447-1", category="cafes", opening_date=date(2023, 4, 4), h3_cell=CAFE_SITE, outcome=1)
P = [{"tool_result": "tr_01", "path": "/openings/0/p"}]


@pytest.fixture
def run(stub_servers, models_mcp):
    async def go(*script, scored: dict | None = None):
        own = score_openings_result()
        models_mcp.reply("score_openings", score_openings_result(scored) if scored else own, own)
        model = ScriptedChatModel.of(*script)
        config = Config(servers=stub_servers, model_factory=lambda _: model, langfuse=lambda: None)
        return await run_item(*recording_harness(config), ITEM)

    return go


SCORE = tool_call("score_openings", {"openings": [{"location": CAFE_SITE, "category": "cafes"}]})


async def test_the_run_is_bound_to_the_opening_date_and_hides_the_business_itself(run, models_mcp):
    await run(SCORE, reply(), explanation(refs=P))

    contexts = [call.meta[QUERY_CONTEXT_META_KEY] for call in models_mcp.calls]
    assert {(c["as_of"], *c["exclude_business_ids"]) for c in contexts} == {("2023-04-04", "394447-1")}


async def test_an_answer_gives_its_probability_and_what_the_judge_needs(run):
    record = await run(SCORE, reply(), explanation(headline="Likely to survive", refs=P))

    assert (record.ending, record.p, record.model_p, record.category_average) == ("prediction", 0.612, 0.612, 0.58)
    assert record.judged.question == ITEM.question
    assert record.judged.results["tr_01"]["result"]["openings"][0]["interval"] == [0.55, 0.67]


@pytest.mark.parametrize(("text", "passes"), [("The model gives 61%.", True), ("The model gives 75%.", False)])
async def test_the_number_check_runs_on_the_shipped_trace(run, text, passes):
    record = await run(SCORE, reply(), explanation(claims=[{"text": text, "refs": P}]))

    assert record.numbers_ok is passes


async def test_an_invalid_answer_is_kept_as_a_failure_with_no_probability(run):
    record = await run(SCORE, reply(), explanation(headline=" "))

    assert (record.ending, record.p, record.judged, record.numbers_ok) == ("invalid_answer", None, None, None)
    assert record.model_p == 0.612


async def test_a_prediction_for_another_category_is_not_scored_against_the_outcome(run):
    other = tool_call("score_openings", {"openings": [{"location": CAFE_SITE, "category": "restaurants"}]})

    record = await run(other, reply(), explanation(refs=P), scored=scored_planned_opening(category="restaurants"))

    assert (record.ending, record.p, record.model_p) == ("prediction", None, 0.612)


async def test_a_call_the_harness_rejects_counts_as_a_failed_tool_call(run):
    record = await run(tool_call("score_site", {}, "c0"), SCORE, reply(), explanation(refs=[{"tool_result": "tr_02", "path": "/openings/0/p"}]))

    assert (record.tool_calls, record.failed_tool_calls) == (2, 1)


async def test_the_model_scores_the_opening_even_when_the_agent_never_asks_for_a_score(run):
    refusal = explanation(kind="refusal", headline="I cannot say.", refs=[], claims=[], refusal_reason="out_of_scope")

    record = await run(reply(), refusal)

    assert (record.ending, record.p, record.model_p, record.category_average) == ("refusal", None, 0.612, 0.58)


async def test_a_refusal_has_no_figures_to_check_and_nothing_to_judge(run):
    refusal = explanation(kind="refusal", headline="I cannot say.", refs=[], claims=[], refusal_reason="out_of_scope")

    record = await run(reply(), refusal)

    assert (record.answered, record.judged, record.numbers_ok) == (True, None, None)
