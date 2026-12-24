"""The LLM judge: two pass/fail questions per answer, in one call (#31). It is advisory (ADR 0004)."""

import json
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel

from harness import ask_json
from judge.config import JudgeConfig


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


async def judge_answer(model: BaseChatModel, judge: JudgeConfig, answer: JudgedAnswer) -> Judgement | None:
    """None when the reply is not the JSON asked for, which the report counts."""
    return await ask_json(model, Judgement, judge.template.format(answer=answer.as_text()))
