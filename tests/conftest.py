from collections.abc import Callable

import pytest
from langchain_core.language_models import BaseChatModel

from fakes import StubServer, serve
from harness import Config, Harness

LATEST_DATA_DATE = "2025-03-31"


@pytest.fixture
async def models_mcp():
    async with serve(StubServer("models-mcp", ("score_openings", "scan_area"))) as stub:
        yield stub


@pytest.fixture
async def chicago_data_mcp():
    async with serve(StubServer("chicago-data-mcp", ("street_history",), latest_data_date=LATEST_DATA_DATE)) as stub:
        yield stub


@pytest.fixture
def stub_servers(models_mcp, chicago_data_mcp) -> dict[str, str]:
    return {"models-mcp": models_mcp.url, "chicago-data-mcp": chicago_data_mcp.url}


@pytest.fixture
def make_harness(stub_servers) -> Callable[[BaseChatModel], Harness]:
    """A Harness wired to the stub servers, with `model` playing every role."""

    def make(model: BaseChatModel) -> Harness:
        return Harness(Config(servers=stub_servers, model_factory=lambda _: model))

    return make
