from collections.abc import Callable
from typing import Any
from uuid import UUID

from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.outputs import LLMResult

from harness.config import Limits
from harness.result import failed


class Budget(AsyncCallbackHandler):
    """Counts one Run's tool calls, tokens, wall time and cost, and says which limit, if any, is over.

    Tool calls count when the model asks for them, so calls the harness rejects count too.
    """

    def __init__(self, limits: Limits, clock: Callable[[], float], models: dict[str, str]) -> None:
        self._limits = limits
        self._models = models
        self._clock = clock
        self._started = clock()
        self._roles: dict[UUID, str | None] = {}
        self.tool_calls = 0
        self.tokens = 0
        self.cost = 0.0

    async def on_chat_model_start(
        self, serialized: Any, messages: Any, *, run_id: UUID, metadata: dict | None = None, **kwargs: Any
    ) -> None:
        self._roles[run_id] = (metadata or {}).get("role")

    async def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        price = self._limits.price(self._models.get(self._roles.pop(run_id, None), ""))
        for generation in (g for gens in response.generations for g in gens):
            message = getattr(generation, "message", None)
            usage = getattr(message, "usage_metadata", None) or {}
            tokens = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
            self.tokens += tokens
            self.cost += tokens * price / 1_000_000
            self.tool_calls += len(getattr(message, "tool_calls", None) or [])

    def usage(self) -> dict[str, Any]:
        return {
            "tool_calls": self.tool_calls,
            "tokens": self.tokens,
            "wall_ms": int((self._clock() - self._started) * 1000),
            "cost_usd": self.cost,
        }

    def check(self) -> dict[str, Any]:
        """The state update for one check: `usage`, plus a `failure` if any limit is over."""
        usage = self.usage()
        used = {
            "tool_calls": usage["tool_calls"],
            "time": usage["wall_ms"] / 1000,
            "tokens": usage["tokens"],
            "cost": usage["cost_usd"],
        }
        limits = {
            "tool_calls": self._limits.tool_calls,
            "time": self._limits.time_s,
            "tokens": self._limits.tokens,
            "cost": self._limits.cost_usd,
        }
        for reason, limit in limits.items():
            if used[reason] > limit:
                detail = f"used {used[reason]:g}, limit {limit:g}"
                return {"usage": usage, **failed(reason, detail)}
        return {"usage": usage}
