"""The harness's one config file. The harness reads only `Config`.

Where a value comes from, first match wins: set in code, an environment variable (`_Variables`), the environment
that `APP_ENV` picks (`ENVIRONMENTS`), the default. The Langfuse and Evidentrace variables stay in their own
modules, so no secret is in `Config`.
"""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any

from langchain_core.language_models import BaseChatModel
from langfuse import Langfuse
from pydantic import PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict

from harness._internal.budget import Limits, is_ollama
from harness.evidentrace import TraceShipper, default_shipper
from harness.tracing import default_langfuse

ROLES = ("gather_facts", "write_answer")

# --- 1. Variables ---


class _Variables(BaseSettings):
    """Every environment variable of the harness: `app_env` is `APP_ENV`. An empty one counts as not set."""

    model_config = SettingsConfigDict(env_ignore_empty=True)

    app_env: str = "local"

    gather_facts_prompt_version: PositiveInt | None = None
    write_answer_prompt_version: PositiveInt | None = None

    gather_facts_model: str | None = None
    write_answer_model: str | None = None
    # `false` for a small model that thinks until its tokens run out.
    write_answer_reasoning: bool | None = None

    # A server with no default URL is used only when its variable is set: places-mcp and models-mcp are not built yet.
    chicago_data_mcp_url: str | None = None
    places_mcp_url: str | None = None
    models_mcp_url: str | None = None


# --- 2. Environments ---

DEFAULT_MODEL = "ollama:qwen3.5:9b"
OLLAMA_LIMITS = {"num_ctx": 32768, "num_predict": 4096}


@dataclass(frozen=True)
class RoleModel:
    """A model string for `init_chat_model("provider:model")` and its keyword arguments."""

    model: str
    kwargs: Mapping[str, Any] = field(default_factory=dict)


ROLE_MODELS: Mapping[str, RoleModel] = MappingProxyType(
    {
        "gather_facts": RoleModel(DEFAULT_MODEL, {"reasoning": False, **OLLAMA_LIMITS}),
        "write_answer": RoleModel(DEFAULT_MODEL, {"reasoning": True, **OLLAMA_LIMITS}),
    }
)


@dataclass(frozen=True)
class Environment:
    """`models` names only the roles that differ from `ROLE_MODELS`.

    `prompt_versions` has no default: with one, a new version for `local` could reach `prod` unseen.
    """

    prompt_versions: Mapping[str, int]
    models: Mapping[str, RoleModel] = field(default_factory=dict)
    limits: Limits = field(default_factory=Limits)


ENVIRONMENTS: Mapping[str, Environment] = MappingProxyType(
    {
        "local": Environment(prompt_versions={"gather_facts": 1, "write_answer": 1}),
        "e2e": Environment(prompt_versions={"gather_facts": 1, "write_answer": 1}),
        "prod": Environment(prompt_versions={"gather_facts": 1, "write_answer": 1}),
    }
)

# --- 3. Fixed facts ---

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

# --- 4. Config ---


def _prompt_versions(environment: Environment, variables: _Variables) -> dict[str, int]:
    return {
        prompt: getattr(variables, f"{prompt}_prompt_version") or version
        for prompt, version in environment.prompt_versions.items()
    }


def _models(environment: Environment, variables: _Variables) -> dict[str, RoleModel]:
    models = {**ROLE_MODELS, **environment.models}
    for role in ROLES:
        if name := getattr(variables, f"{role}_model"):
            # One provider's options mean nothing to another.
            options = models[role] if is_ollama(models[role].model) else ROLE_MODELS[role]
            models[role] = RoleModel(name, options.kwargs if is_ollama(name) else {})
    writer = models["write_answer"]
    if variables.write_answer_reasoning is not None and is_ollama(writer.model):
        models["write_answer"] = replace(
            writer, kwargs={**writer.kwargs, "reasoning": variables.write_answer_reasoning}
        )
    return models


def _servers(variables: _Variables) -> dict[str, str]:
    urls = dict(SERVER_URLS)
    for name in ROUTING.values():
        if url := getattr(variables, f"{name.replace('-', '_')}_url"):
            urls[name] = url
    return urls


def init_role_model(role_model: RoleModel) -> BaseChatModel:
    from langchain.chat_models import init_chat_model

    return init_chat_model(role_model.model, **role_model.kwargs)


@dataclass(frozen=True)
class Config:
    """A field left at `None` is filled from the variables and the environment."""

    environment: str | None = None
    prompt_versions: Mapping[str, int] | None = None
    models: Mapping[str, RoleModel] | None = None
    limits: Limits | None = None
    servers: Mapping[str, str] | None = None
    routing: Mapping[str, str] = ROUTING
    data_date_server: str = DATA_DATE_SERVER
    model_factory: Callable[[RoleModel], BaseChatModel] = field(default=init_role_model)
    clock: Callable[[], float] = time.monotonic
    langfuse: Callable[[], Langfuse | None] = default_langfuse
    evidentrace: Callable[[], TraceShipper] = default_shipper

    def __post_init__(self) -> None:
        variables = _Variables()
        name = self.environment or variables.app_env
        if name not in ENVIRONMENTS:
            raise ValueError(f"unknown environment {name!r}; APP_ENV is one of {', '.join(ENVIRONMENTS)}")
        environment = ENVIRONMENTS[name]
        filled = {
            "environment": name,
            "prompt_versions": _prompt_versions(environment, variables),
            "models": _models(environment, variables),
            "limits": environment.limits,
            "servers": _servers(variables),
        }
        for key, value in filled.items():
            if getattr(self, key) is None:
                object.__setattr__(self, key, value)
        for role_model in self.models.values():
            if self.limits.price(role_model.model) is None:
                raise ValueError(
                    f"no price for {role_model.model!r}, so the cost limit cannot work; "
                    "add it to USD_PER_MTOK in harness/_internal/budget.py"
                )

    def summary(self) -> str:
        """One line for the start-up log. It names the servers but not their URLs, which can hold credentials."""
        steps = [f"{role} v{self.prompt_versions[role]} on {self.models[role].model}" for role in ROLES]
        return "; ".join([f"environment {self.environment}", *steps, f"servers {', '.join(self.servers)}"])
