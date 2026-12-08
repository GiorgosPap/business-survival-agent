from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, model_validator

from agent.explanation import AnswerKind, Explanation, RefusalReason
from contracts import ErrorCode, FailureReason, ScanAreaResult, ScoredPlannedOpening, YearCounts


class ToolCallRecord(BaseModel):
    id: str
    server: str
    tool: str
    args: dict
    ok: bool
    error_code: ErrorCode | None = None
    ms: int
    retried: bool = False


class Usage(BaseModel):
    tool_calls: int
    tokens: int
    wall_ms: int
    cost_usd: float


class Failure(BaseModel):
    reason: FailureReason
    detail: str | list[str] | None = None


def failed(reason: FailureReason, detail: str | list[str] | None = None) -> dict:
    """The graph-state update that ends a Run as a couldn't-finish."""
    return {"failure": Failure(reason=reason, detail=detail).model_dump()}


class Comparison(BaseModel):
    openings: list[ScoredPlannedOpening]
    too_close_to_call: list[tuple[int, int]]


class History(BaseModel):
    by_year: list[YearCounts]
    active_on_as_of: int


CaveatCode = Literal["as_of_today", "that_not_why", "seen_in_training"]


class Refusal(BaseModel):
    reason: RefusalReason


class Answer(BaseModel):
    """The card: the LLM's explanation plus figures copied from tool results, never from the explanation."""

    kind: AnswerKind
    run_id: str
    question: str
    as_of: date
    explanation: Explanation
    caveats: list[CaveatCode] = []
    prediction: ScoredPlannedOpening | None = None
    comparison: Comparison | None = None
    area_search: ScanAreaResult | None = None
    history: History | None = None
    refusal: Refusal | None = None


class RunResult(BaseModel):
    run_id: str
    thread_id: str
    answer: Answer | None = None
    failure: Failure | None = None
    tool_call_records: list[ToolCallRecord]
    usage: Usage
    prompt_hashes: dict[str, str]
    models: dict[str, str]
    trace_id: str | None = None

    @model_validator(mode="after")
    def _exactly_one_outcome(self) -> Self:
        if (self.answer is None) == (self.failure is None):
            raise ValueError("a RunResult holds exactly one of answer or failure")
        return self
