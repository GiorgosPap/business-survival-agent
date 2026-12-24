"""One agent Run per eval item, kept as a record that the judge, the labeller and the report read."""

import random
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from pydantic import BaseModel

from evals.items import SEED, EvalItem
from harness import Config, Harness
from harness.comparators import claim_figures
from harness.evidentrace import TraceShipper
from judge import JudgedAnswer

LABELLED_RUNS = 150


class RunRecord(BaseModel):
    item: EvalItem
    run_id: str
    # The answer kind, or the reason of a couldn't-finish.
    result: str
    answered: bool
    p: float | None = None
    # B2+N's own figures for this Opening: they are there even when the Run did not finish.
    model_p: float | None = None
    category_average: float | None = None
    judged: JudgedAnswer | None = None
    numbers_ok: bool | None = None
    numbers_detail: str | None = None
    tool_calls: int
    failed_tool_calls: int
    tokens: int
    wall_ms: int


class TraceKeeper:
    """Passes each Evidentrace trace on, and keeps the last one: the number check runs on what was shipped."""

    def __init__(self, shipper: TraceShipper) -> None:
        self._shipper = shipper
        self.last: dict[str, Any] = {}

    def ship(self, trace: dict[str, Any]) -> None:
        self.last = trace
        self._shipper.ship(trace)


def recording_harness(config: Config) -> tuple[Harness, TraceKeeper]:
    keeper = TraceKeeper(config.evidentrace())
    return Harness(replace(config, evidentrace=lambda: keeper)), keeper


def _model_score(item: EvalItem, tool_calls: list[dict[str, Any]]) -> dict[str, Any] | None:
    """What `score_openings` last said about this Opening. A score for another site or category does not count."""
    scores = [
        opening
        for call in tool_calls
        if call["ok"] and call["tool"] == "score_openings"
        for opening in call["result"]["openings"]
        if (opening["location"], opening["category"]) == (item.h3_cell, item.category)
    ]
    return scores[-1] if scores else None


def _judged(trace: dict[str, Any], explanation: dict[str, Any]) -> JudgedAnswer:
    cited = {ref["tool_result"] for c in [explanation["headline"], *explanation["claims"]] for ref in c["refs"]}
    # `consistent` needs the probability and its interval, so the score is there even when no claim cites it.
    return JudgedAnswer(
        question=trace["question"],
        explanation=explanation,
        results={
            call["id"]: {"tool": call["tool"], "result": call["result"]}
            for call in trace["tool_calls"]
            if call["ok"] and (call["id"] in cited or call["tool"] == "score_openings")
        },
    )


async def run_item(harness: Harness, traces: TraceKeeper, item: EvalItem) -> RunRecord:
    """Asks about the Opening as of its own opening date, with the Business itself hidden."""
    result = await harness.run(item.question, as_of=item.opening_date, exclude_business_ids=[item.business_id])
    trace = traces.last
    answer = result.answer
    score = _model_score(item, trace["tool_calls"])
    record = RunRecord(
        item=item,
        run_id=result.run_id,
        result=trace["outcome"],
        answered=answer is not None,
        model_p=score and score["p"],
        category_average=score and score["category_average"]["value"],
        tool_calls=len(result.tool_call_records),
        failed_tool_calls=sum(call.error_code == "INVALID_ARGUMENT" for call in result.tool_call_records),
        tokens=result.usage.tokens,
        wall_ms=result.usage.wall_ms,
    )
    if answer is None:
        return record
    numbers_ok, numbers_detail = claim_figures.match(trace["claims"])
    card = answer.prediction
    about_this_opening = card and (card.location, card.category) == (item.h3_cell, item.category)
    return record.model_copy(
        update={
            "p": card.p if about_this_opening else None,
            "judged": _judged(trace, answer.explanation.model_dump()),
            "numbers_ok": numbers_ok,
            "numbers_detail": numbers_detail,
        }
    )


def runs_to_label(records: Sequence[RunRecord]) -> list[RunRecord]:
    answers = sorted((r for r in records if r.judged), key=lambda r: r.item.business_id)
    return random.Random(SEED).sample(answers, min(LABELLED_RUNS, len(answers)))
