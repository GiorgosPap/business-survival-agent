from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from agent.narrative import AnswerKind, Narrative, RefusalReason
from contracts import ErrorCode, FailureReason, ScanAreaResult, ScoredOpening, YearCounts


class LedgerEntry(BaseModel):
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


class Comparison(BaseModel):
    openings: list[ScoredOpening]
    ranking: list[int] = Field(description="indexes into openings, highest p first")
    too_close_to_call: list[tuple[int, int]]


class History(BaseModel):
    by_year: list[YearCounts]
    active_on_as_of: int


CaveatCode = Literal["as_of_today", "that_not_why", "interval_is_calibration", "seen_in_training", "pool_mostly_pre_2020"]


class Refusal(BaseModel):
    reason: RefusalReason


class Answer(BaseModel):
    """The card: the LLM's narrative plus figures copied from tool results, never from the narrative."""

    kind: AnswerKind
    run_id: str
    question: str
    as_of: date
    narrative: Narrative
    caveats: list[CaveatCode] = []
    prediction: ScoredOpening | None = None
    comparison: Comparison | None = None
    area_search: ScanAreaResult | None = None
    history: History | None = None
    refusal: Refusal | None = None


class RunResult(BaseModel):
    run_id: str
    thread_id: str
    answer: Answer | None = None
    failure: Failure | None = None
    ledger: list[LedgerEntry]
    usage: Usage
    prompt_hashes: dict[str, str]
    models: dict[str, str]
    trace_id: str | None = None

    @model_validator(mode="after")
    def _exactly_one_outcome(self) -> Self:
        if (self.answer is None) == (self.failure is None):
            raise ValueError("a RunResult holds exactly one of answer or failure")
        return self
