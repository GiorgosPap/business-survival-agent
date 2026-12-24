"""The LLM judge: two pass/fail questions per answer, in one call (#31). It is advisory (ADR 0004)."""

import hashlib
import json
import os
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel

from harness import RoleModel, ask_json

DEFAULT_JUDGE = "ollama:gemma4:12b"

PROMPT = """\
You check an answer that an assistant wrote about a business opening in Chicago. You see the question, the answer \
and the tool results the answer cites. Judge only the wording. Do not judge whether the prediction is right.

grounded: "pass" when every sentence says what its cited tool result says. "fail" when any sentence says something \
that its cited result does not say, or gives a cause that the result does not give.

consistent: "pass" when the wording fits the probability "p" and its "interval". "fail" when it does not. \
For example, "likely to survive" fails at p = 0.41, and "certain" fails when the interval is wide.

Give each verdict a reason of one short sentence.

{answer}"""

JUDGE_PROMPT_HASHES = {"judge": hashlib.sha256(PROMPT.encode()).hexdigest()[:8]}


class Verdict(BaseModel):
    verdict: Literal["pass", "fail"]
    reason: str


class Judgement(BaseModel):
    grounded: Verdict
    consistent: Verdict


class JudgedAnswer(BaseModel):
    """What the judge and the person who labels both see. `results` holds the cited tool results by ID."""

    question: str
    explanation: dict[str, Any]
    results: dict[str, dict[str, Any]]

    def as_text(self) -> str:
        claims = [("Headline", self.explanation["headline"]), *(("Claim", c) for c in self.explanation["claims"])]
        lines = [f"Question: {self.question}", ""]
        for label, claim in claims:
            refs = ", ".join(f"{ref['tool_result']} {ref['path']}" for ref in claim["refs"])
            lines.append(f"{label}: {claim['text']} [{refs or 'no ref'}]")
        for result_id, result in self.results.items():
            lines += ["", f"{result_id} ({result['tool']}):", json.dumps(result["result"], ensure_ascii=False)]
        return "\n".join(lines)


def judge_model() -> RoleModel:
    """`JUDGE_MODEL` tries another model. The default is of another family than the agent."""
    return RoleModel(os.environ.get("JUDGE_MODEL") or DEFAULT_JUDGE).with_ollama(
        reasoning=False, num_ctx=16384, temperature=0
    )


async def judge_answer(model: BaseChatModel, answer: JudgedAnswer) -> Judgement | None:
    """None when the reply is not the JSON asked for, which the report counts."""
    return await ask_json(model, Judgement, PROMPT.format(answer=answer.as_text()))
