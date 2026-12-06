from collections.abc import Callable

import pytest
from langchain_core.language_models import BaseChatModel

from fakes import StubServer, serve
from harness import Config, Harness


@pytest.fixture
async def models_mcp():
    async with serve(StubServer("models-mcp", ("score_openings", "scan_area"))) as stub:
        yield stub


@pytest.fixture
async def chicago_data_mcp():
    async with serve(StubServer("chicago-data-mcp", ("street_history",))) as stub:
        yield stub


@pytest.fixture
def make_harness(models_mcp, chicago_data_mcp) -> Callable[[BaseChatModel], Harness]:
    """A Harness wired to the stub servers, with `model` playing every role."""
    servers = {"models-mcp": models_mcp.url, "chicago-data-mcp": chicago_data_mcp.url}

    def make(model: BaseChatModel) -> Harness:
        return Harness(Config(servers=servers, model_factory=lambda role: model))

    return make
