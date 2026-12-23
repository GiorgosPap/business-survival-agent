import json
from collections.abc import Iterable
from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

USAGE = {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}


class ScriptedChatModel(GenericFakeChatModel):
    """Replays a fixed script of AIMessages (or exceptions to raise) and records every call.

    LangChain's own fakes lack `bind_tools` and reject `with_structured_output(method=...)`.
    """

    calls: list[dict] = []

    @classmethod
    def of(cls, *script: BaseMessage | BaseException) -> "ScriptedChatModel":
        return cls(messages=iter(script))

    def bind_tools(self, tools: list[Any], **kwargs: Any):
        return self.bind(tools=tools, **kwargs)

    def with_structured_output(self, schema: Any, *, method: str = "function_calling", **kwargs: Any):
        return self.bind(structured_output_method=method) | RunnableLambda(
            lambda m: schema.model_validate_json(m.content)
        )

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls.append({"messages": [m.model_dump() for m in messages], "kwargs": kwargs})
        nxt = next(self.messages)
        if isinstance(nxt, BaseException):
            raise nxt
        return ChatResult(generations=[ChatGeneration(message=nxt)])

    @property
    def seen_text(self) -> str:
        """Everything the model was ever shown, as one string, for "never reached the LLM" checks."""
        return json.dumps([c["messages"] for c in self.calls], default=str)


def tool_call(name: str, args: dict, call_id: str = "c1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"id": call_id, "name": name, "args": args}], usage_metadata=USAGE)


def reply(text: str = "") -> AIMessage:
    return AIMessage(content=text, usage_metadata=USAGE)


def explanation(
    kind: str = "prediction",
    headline: str = "Likely to survive",
    claims: Iterable[dict] | None = None,
    follow_ups: Iterable[str] = (),
    refs: Iterable[dict] = ({"tool_result": "tr_01", "path": "/openings/0/p"},),
    refusal_reason: str | None = None,
) -> AIMessage:
    """The write_answer model's reply: a explanation as JSON text."""
    if claims is None:
        claims = [{"text": "The model gives 61%.", "refs": list(refs)}]
    body = {
        "kind": kind,
        "headline": {"text": headline, "refs": list(refs)},
        "claims": list(claims),
        "follow_ups": list(follow_ups),
        "refusal_reason": refusal_reason,
    }
    return AIMessage(content=json.dumps(body), usage_metadata=USAGE)
