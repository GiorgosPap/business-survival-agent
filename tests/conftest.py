from collections.abc import Callable
from typing import Any

import pytest
from langchain_core.language_models import BaseChatModel

from fakes import StubServer, serve
from harness import Config, Harness


@pytest.fixture
async def models_mcp():
    async with serve(StubServer("models-mcp", ("score_openings",))) as stub:
        yield stub


@pytest.fixture
def make_harness(models_mcp) -> Callable[..., Harness]:
    """A Harness wired to the stub servers, with `model` playing every role; `config` overrides other Config fields."""

    def make(model: BaseChatModel, **config: Any) -> Harness:
        return Harness(Config(servers={"models-mcp": models_mcp.url}, model_factory=lambda role: model, **config))

    return make
