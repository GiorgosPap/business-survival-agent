import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from langchain_core.language_models import BaseChatModel

ROUTING: Mapping[str, str] = MappingProxyType({"score_openings": "models-mcp"})

ROLE_MODELS: Mapping[str, tuple[str, dict]] = MappingProxyType(
    {
        "tool_caller": ("ollama:qwen3.5:9b", {"reasoning": False, "num_ctx": 32768, "num_predict": 4096}),
        "final_answer": ("ollama:qwen3.5:9b", {"reasoning": True, "num_ctx": 32768, "num_predict": 4096}),
    }
)


def init_role_model(role: str) -> BaseChatModel:
    from langchain.chat_models import init_chat_model

    model, kwargs = ROLE_MODELS[role]
    return init_chat_model(model, **kwargs)


@dataclass(frozen=True)
class Limits:
    """Per-Run budgets. `usd_per_mtok` prices each role's tokens; a role not listed (local Ollama) costs $0."""

    tool_calls: int = 12
    time_s: float = 300
    tokens: int = 100_000
    cost_usd: float = 0.50
    usd_per_mtok: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Config:
    servers: Mapping[str, str]
    routing: Mapping[str, str] = ROUTING
    model_factory: Callable[[str], BaseChatModel] = field(default=init_role_model)
    limits: Limits = field(default_factory=Limits)
    clock: Callable[[], float] = time.monotonic
