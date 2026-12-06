from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from langchain_core.language_models import BaseChatModel

ROUTING: Mapping[str, str] = MappingProxyType({"score_openings": "models-mcp", "scan_area": "models-mcp", "street_history": "chicago-data-mcp"})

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
class Config:
    servers: Mapping[str, str]
    routing: Mapping[str, str] = ROUTING
    model_factory: Callable[[str], BaseChatModel] = field(default=init_role_model)
