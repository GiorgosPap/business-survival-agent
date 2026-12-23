"""The harness's one config file: models per role, server URLs, tool → server routing, Run budgets.

Environment variables override the defaults: `TOOL_CALLER_MODEL`, `FINAL_ANSWER_MODEL`,
`FINAL_ANSWER_REASONING` (`false` for a small model that thinks until its tokens run out)
and `<SERVER>_URL` (e.g. `MODELS_MCP_URL`). A server with no default URL is used only when its
variable is set: `places-mcp` and `models-mcp` are not built yet.
"""

import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from langchain_core.language_models import BaseChatModel
from langfuse import Langfuse

from harness.evidentrace import TraceShipper, default_shipper
from harness.tracing import default_langfuse

ROLES = ("tool_caller", "final_answer")

ROUTING: Mapping[str, str] = MappingProxyType(
    {
        "resolve_location": "chicago-data-mcp",
        "resolve_area": "chicago-data-mcp",
        "find_business": "chicago-data-mcp",
        "score_openings": "models-mcp",
        "scan_area": "models-mcp",
        "street_history": "chicago-data-mcp",
        "get_neighbourhood": "chicago-data-mcp",
        "get_busyness": "places-mcp",
    }
)

SERVER_URLS: Mapping[str, str] = MappingProxyType(
    {
        "chicago-data-mcp": "http://127.0.0.1:8001/mcp",
    }
)

DATA_DATE_SERVER = "chicago-data-mcp"

DEFAULT_MODEL = "ollama:qwen3.5:9b"
OLLAMA_LIMITS = {"num_ctx": 32768, "num_predict": 4096}


@dataclass(frozen=True)
class RoleModel:
    """A model string for `init_chat_model("provider:model")` and its keyword arguments."""

    model: str
    kwargs: Mapping[str, Any] = field(default_factory=dict)


ROLE_MODELS: Mapping[str, RoleModel] = MappingProxyType(
    {
        "tool_caller": RoleModel(DEFAULT_MODEL, {"reasoning": False, **OLLAMA_LIMITS}),
        "final_answer": RoleModel(DEFAULT_MODEL, {"reasoning": True, **OLLAMA_LIMITS}),
    }
)


def role_models() -> dict[str, RoleModel]:
    models = {}
    for role, default in ROLE_MODELS.items():
        override = os.environ.get(f"{role.upper()}_MODEL")
        if not override:
            models[role] = default
        elif override.startswith("ollama:"):
            models[role] = RoleModel(override, default.kwargs)
        else:
            # The Ollama options mean nothing to another provider.
            models[role] = RoleModel(override)
    if os.environ.get("FINAL_ANSWER_REASONING", "").lower() == "false" and "reasoning" in models["final_answer"].kwargs:
        writer = models["final_answer"]
        models["final_answer"] = RoleModel(writer.model, {**writer.kwargs, "reasoning": False})
    return models


def server_urls() -> dict[str, str]:
    urls = dict(SERVER_URLS)
    for name in ROUTING.values():
        if url := os.environ.get(f"{name.upper().replace('-', '_')}_URL"):
            urls[name] = url
    return urls


def init_role_model(role_model: RoleModel) -> BaseChatModel:
    from langchain.chat_models import init_chat_model

    return init_chat_model(role_model.model, **role_model.kwargs)


@dataclass(frozen=True)
class Limits:
    """Per-Run budgets. `usd_per_mtok` prices tokens per model string; an unlisted or `ollama:` model costs $0."""

    tool_calls: int = 12
    time_s: float = 300
    tokens: int = 100_000
    cost_usd: float = 0.50
    usd_per_mtok: Mapping[str, float] = field(default_factory=dict)

    def price(self, model: str) -> float:
        return 0.0 if model.startswith("ollama:") else self.usd_per_mtok.get(model, 0.0)


@dataclass(frozen=True)
class Config:
    servers: Mapping[str, str] = field(default_factory=server_urls)
    routing: Mapping[str, str] = ROUTING
    models: Mapping[str, RoleModel] = field(default_factory=role_models)
    model_factory: Callable[[RoleModel], BaseChatModel] = field(default=init_role_model)
    data_date_server: str = DATA_DATE_SERVER
    limits: Limits = field(default_factory=Limits)
    clock: Callable[[], float] = time.monotonic
    langfuse: Callable[[], Langfuse | None] = default_langfuse
    evidentrace: Callable[[], TraceShipper] = default_shipper
