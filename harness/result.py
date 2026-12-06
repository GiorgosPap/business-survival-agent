from datetime import date
from typing import Self

from pydantic import BaseModel, model_validator

from agent.narrative import AnswerKind, Narrative
from contracts import ErrorCode, FailureReason, ScoredOpening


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


class Answer(BaseModel):
    """The card: the LLM's narrative plus figures copied from tool results, never from the narrative."""

    kind: AnswerKind
    run_id: str
    question: str
    as_of: date
    narrative: Narrative
    prediction: ScoredOpening | None = None


class RunResult(BaseModel):
    run_id: str
    thread_id: str
    answer: Answer | None = None
    failure: Failure | None = None
    ledger: list[LedgerEntry]
    usage: Usage
    prompt_hashes: dict[str, str]
    models: dict[str, str]

    @model_validator(mode="after")
    def _exactly_one_outcome(self) -> Self:
        if (self.answer is None) == (self.failure is None):
            raise ValueError("a RunResult holds exactly one of answer or failure")
        return self
