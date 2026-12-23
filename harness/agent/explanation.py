from typing import Literal

from pydantic import BaseModel

AnswerKind = Literal["prediction", "comparison", "area_search", "history", "refusal"]
RefusalReason = Literal["unsupported_category", "outside_chicago", "out_of_scope"]


class Ref(BaseModel):
    tool_result: str
    path: str


class Claim(BaseModel):
    text: str
    refs: list[Ref] = []


class Explanation(BaseModel):
    """The only part of an answer the LLM writes.

    Limits (≤8 claims, ≤3 follow-ups, ≥1 ref per claim) are checked by `validate`, not here,
    so a breach is an `invalid_answer` and the schema sent to the model stays simple.
    """

    kind: AnswerKind
    headline: Claim
    claims: list[Claim] = []
    follow_ups: list[str] = []
    refusal_reason: RefusalReason | None = None
