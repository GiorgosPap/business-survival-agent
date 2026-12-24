from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any
from uuid import UUID

from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.outputs import LLMResult

from harness._internal.failures import failed


@dataclass(frozen=True)
class Price:
    """USD per 1M tokens."""

    input: float
    output: float


FREE = Price(input=0, output=0)

# List prices on 2026-12-23. Cached input counts at the full input price, so the real cost can be lower.
# Prices for long prompts are left out: they start at 100K tokens or more, where the token budget ends the Run.
# https://platform.claude.com/docs/en/about-claude/pricing and https://developers.openai.com/api/docs/pricing
USD_PER_MTOK: Mapping[str, Price] = MappingProxyType(
    {
        "anthropic:claude-haiku-5-5": Price(input=0.10, output=0.50),
        "anthropic:claude-sonnet-5-6": Price(input=2, output=10),
        "anthropic:claude-opus-5-6": Price(input=4, output=20),
        "openai:gpt-6-luna": Price(input=0.10, output=0.50),
        "openai:gpt-5.4-mini": Price(input=0.75, output=4.50),
        "openai:gpt-6.3-astra": Price(input=8, output=40),
    }
)


def is_ollama(model: str) -> bool:
    return model.startswith("ollama:")


@dataclass(frozen=True)
class Limits:
    """Per-Run budgets. `usd_per_mtok` prices each model string; an `ollama:` model is free."""

    tool_calls: int = 12
    time_s: float = 300
    tokens: int = 100_000
    cost_usd: float = 0.50
    usd_per_mtok: Mapping[str, Price] = field(default_factory=lambda: USD_PER_MTOK)

    def price(self, model: str) -> Price | None:
        """None when the model is not free and has no price, so its cost cannot be counted."""
        return FREE if is_ollama(model) else self.usd_per_mtok.get(model)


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
        price = self._limits.price(self._models.get(self._roles.pop(run_id, None), "")) or FREE
        for generation in (g for gens in response.generations for g in gens):
            message = getattr(generation, "message", None)
            usage = getattr(message, "usage_metadata", None) or {}
            read, written = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
            self.tokens += read + written
            self.cost += (read * price.input + written * price.output) / 1_000_000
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
