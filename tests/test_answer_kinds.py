from datetime import date

import pytest

from fakes import (
    CAFE_SITE,
    CELL_A,
    CELL_B,
    ScriptedChatModel,
    narrative,
    reply,
    resolve_location_result,
    scan_area_result,
    score_openings_result,
    scored_opening,
    street_history_result,
    tool_call,
    tool_error,
)

AS_OF = date(2025, 6, 30)
SCORE_CAFE = {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}
SECOND_SITE = "8f2664c1a4d1a1b"
RESOLVE = ("resolve_location", {"address": "1200 N Milwaukee Ave"})
RESOLVE_SECOND = ("resolve_location", {"address": "1300 N Milwaukee Ave"})
SCORED_REF = {"tool_result": "tr_02", "path": "/openings/0/p"}


@pytest.fixture(autouse=True)
def resolvable_sites(chicago_data_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result(), resolve_location_result(SECOND_SITE))


def script(*steps) -> ScriptedChatModel:
    """Tool calls as (name, args), then the final narrative."""
    *calls, final = steps
    msgs = [tool_call(name, args, call_id=f"c{i}") for i, (name, args) in enumerate(calls)]
    return ScriptedChatModel.of(*msgs, reply(), final)


@pytest.mark.parametrize(
    ("ref", "problem"),
    [
        ({"tool_result": "tr_07", "path": "/openings/0/p"}, "tr_07"),
        ({"tool_result": "tr_02", "path": "/openings/3/p"}, "/openings/3/p"),
        ({"tool_result": "tr_02", "path": "openings"}, "openings"),
    ],
    ids=["unknown-result", "pointer-misses", "not-a-pointer"],
)
async def test_a_ref_that_does_not_resolve_in_this_run_is_invalid_answer(make_harness, models_mcp, ref, problem):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(script(RESOLVE, ("score_openings", SCORE_CAFE), narrative(refs=[ref]))).run(
        "Would a café survive here?", as_of=AS_OF
    )

    assert result.answer is None
    assert result.failure.reason == "invalid_answer"
    assert any(problem in d for d in result.failure.detail)


TWO_SITES = score_openings_result(scored_opening(), scored_opening(location="8f2664c1a4d1a1b", p=0.48))


@pytest.mark.parametrize(
    ("stub_reply", "final"),
    [
        (TWO_SITES, narrative(kind="prediction", refs=[SCORED_REF])),
        (score_openings_result(), narrative(kind="comparison", refs=[SCORED_REF])),
        (score_openings_result(), narrative(kind="area_search", refs=[SCORED_REF])),
        (score_openings_result(), narrative(kind="history", refs=[SCORED_REF])),
        (score_openings_result(), narrative(kind="refusal", refs=[SCORED_REF])),
        (tool_error("OUTSIDE_CHICAGO"), narrative(kind="prediction", refs=[], claims=[])),
    ],
    ids=["prediction-of-2", "comparison-of-1", "area-without-scan", "history-without-street", "refusal-no-reason",
         "prediction-on-error"],
)
async def test_a_kind_that_does_not_fit_the_run_is_invalid_answer(make_harness, models_mcp, stub_reply, final):
    models_mcp.reply("score_openings", stub_reply)

    result = await make_harness(script(RESOLVE, ("score_openings", SCORE_CAFE), final)).run("Any question", as_of=AS_OF)

    assert result.answer is None
    assert result.failure.reason == "invalid_answer"
    assert any("kind" in d for d in result.failure.detail)


SCORE_TWO = {"openings": [{"location": CAFE_SITE, "category": "cafes"}, {"location": SECOND_SITE, "category": "cafes"}]}
TWO_REF = {"tool_result": "tr_03", "path": "/openings/1/p"}


async def test_a_comparison_card_copies_the_sites_ranking_and_too_close_pairs(make_harness, models_mcp):
    models_mcp.reply(
        "score_openings",
        score_openings_result(
            scored_opening(p=0.48, interval=(0.41, 0.55)),
            scored_opening(location=SECOND_SITE, p=0.612),
            too_close_to_call=[(0, 1)],
        ),
    )

    result = await make_harness(
        script(RESOLVE, RESOLVE_SECOND, ("score_openings", SCORE_TWO), narrative(kind="comparison", refs=[TWO_REF]))
    ).run("Which of these two sites is better for a café?", as_of=AS_OF)

    comparison = result.answer.comparison
    assert [o.location for o in comparison.openings] == [CAFE_SITE, SECOND_SITE]
    assert comparison.openings[0].interval == (0.41, 0.55)
    assert comparison.ranking == [1, 0]
    assert comparison.too_close_to_call == [(0, 1)]
    assert result.answer.prediction is None


async def test_an_area_search_card_copies_counts_cells_and_the_category_average(make_harness, models_mcp):
    models_mcp.reply("scan_area", scan_area_result())

    result = await make_harness(
        script(
            ("scan_area", {"community_area_id": 22, "category": "cafes"}),
            narrative(kind="area_search", refs=[{"tool_result": "tr_01", "path": "/highlighted/0/p"}]),
        )
    ).run("Where in Logan Square would a café do best?", as_of=AS_OF)

    area = result.answer.area_search
    assert (area.scored, area.skipped, area.highlighted_total, area.area_low_confidence) == (310, 12, 2, False)
    assert [c.cell for c in area.highlighted] == [CELL_A, CELL_B]
    assert area.highlighted[0].interval == (0.6, 0.71)
    assert area.category_average.range == (0.52, 0.64)


async def test_a_history_card_copies_the_counts_per_year(make_harness, chicago_data_mcp):
    chicago_data_mcp.reply("street_history", street_history_result())

    result = await make_harness(
        script(
            ("street_history", {"street": "N Milwaukee Ave", "from_number": 1200, "to_number": 1400}),
            narrative(kind="history", refs=[{"tool_result": "tr_01", "path": "/by_year/1/exits"}]),
        )
    ).run("What happened to shops on this block?", as_of=AS_OF)

    history = result.answer.history
    assert [(y.year, y.openings, y.exits, y.lapses) for y in history.by_year] == [(2023, 4, 1, 0), (2024, 2, 3, 1)]
    assert history.active_on_as_of == 17


async def test_a_refusal_card_carries_the_reason_code_the_llm_picked(make_harness):
    final = narrative(kind="refusal", refs=[], claims=[], refusal_reason="out_of_scope")

    result = await make_harness(script(final)).run("What rent should I pay?", as_of=AS_OF)

    assert result.answer.refusal.reason == "out_of_scope"
    assert result.ledger == []


def lookalike(opening_month: str) -> dict:
    return {
        "business_id": f"b-{opening_month}",
        "rank": 1,
        "distance_m": 120.0,
        "opening_month": opening_month,
        "community_area": 22,
        "outcome": "survival",
        "matched": [],
    }


async def test_a_prediction_card_flags_seen_in_training_and_an_old_lookalike_pool(make_harness, models_mcp):
    opening = scored_opening()
    opening["seen_in_training"] = True
    opening["lookalikes"]["results"] = [lookalike(m) for m in ("2016-04", "2018-09", "2021-02")]
    models_mcp.reply("score_openings", score_openings_result(opening))

    result = await make_harness(script(RESOLVE, ("score_openings", SCORE_CAFE), narrative(refs=[SCORED_REF]))).run(
        "Would a café survive here?", as_of=AS_OF
    )

    assert set(result.answer.caveats) == {
        "as_of_today",
        "that_not_why",
        "interval_is_calibration",
        "seen_in_training",
        "pool_mostly_pre_2020",
    }


async def test_a_plain_prediction_card_carries_only_the_standing_caveats(make_harness, models_mcp):
    opening = scored_opening()
    opening["lookalikes"]["results"] = [lookalike(m) for m in ("2016-04", "2021-02")]
    models_mcp.reply("score_openings", score_openings_result(opening))

    result = await make_harness(script(RESOLVE, ("score_openings", SCORE_CAFE), narrative(refs=[SCORED_REF]))).run(
        "Would a café survive here?", as_of=AS_OF
    )

    assert set(result.answer.caveats) == {"as_of_today", "that_not_why", "interval_is_calibration"}


async def test_a_history_card_has_no_caveats(make_harness, chicago_data_mcp):
    chicago_data_mcp.reply("street_history", street_history_result())

    result = await make_harness(
        script(
            ("street_history", {"street": "N Milwaukee Ave", "from_number": 1200, "to_number": 1400}),
            narrative(kind="history", refs=[{"tool_result": "tr_01", "path": "/active_on_as_of"}]),
        )
    ).run("What happened to shops on this block?", as_of=AS_OF)

    assert result.answer.caveats == []
