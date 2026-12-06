from collections.abc import Callable
from typing import Any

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
    async with serve(StubServer("chicago-data-mcp", ("resolve_location", "street_history"), latest_data_date=LATEST_DATA_DATE)) as stub:
        yield stub


@pytest.fixture
def stub_servers(models_mcp, chicago_data_mcp) -> dict[str, str]:
    return {"models-mcp": models_mcp.url, "chicago-data-mcp": chicago_data_mcp.url}


@pytest.fixture
def make_harness(stub_servers) -> Callable[..., Harness]:
    """A Harness wired to the stub servers, with `model` playing every role; `config` overrides other Config fields."""

    def make(model: BaseChatModel, **config: Any) -> Harness:
        return Harness(Config(servers=stub_servers, model_factory=lambda _: model, **config))

    return make
