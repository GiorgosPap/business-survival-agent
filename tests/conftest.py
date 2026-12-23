import uuid
from collections.abc import Callable
from typing import Any
from dataclasses import dataclass

import pytest
from langchain_core.language_models import BaseChatModel
from langfuse import Langfuse
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from fakes import StubServer, serve
from harness import Config, Harness
from harness.evidentrace import NullShipper
from harness.tracing import exports

LATEST_DATA_DATE = "2025-03-31"


@pytest.fixture
async def models_mcp():
    async with serve(StubServer("models-mcp", ("score_openings", "scan_area"))) as stub:
        yield stub


@pytest.fixture
async def chicago_data_mcp():
    async with serve(StubServer("chicago-data-mcp", ("resolve_location", "street_history", "get_neighbourhood"), latest_data_date=LATEST_DATA_DATE)) as stub:
        yield stub


@pytest.fixture
def stub_servers(models_mcp, chicago_data_mcp) -> dict[str, str]:
    return {"models-mcp": models_mcp.url, "chicago-data-mcp": chicago_data_mcp.url}


@dataclass
class InMemoryLangfuse:
    client: Langfuse
    exporter: InMemorySpanExporter

    def spans(self) -> list[ReadableSpan]:
        self.client.flush()
        return list(self.exporter.get_finished_spans())


@pytest.fixture
def langfuse():
    # Langfuse keeps one span processor per public key, so a shared key would leak spans across tests.
    exporter = InMemorySpanExporter()
    client = Langfuse(
        public_key=f"pk-test-{uuid.uuid4().hex}",
        secret_key="sk-test",
        base_url="http://127.0.0.1:1",
        tracer_provider=TracerProvider(),
        span_exporter=exporter,
        should_export_span=exports,
    )
    yield InMemoryLangfuse(client, exporter)
    client.shutdown()


@pytest.fixture
def make_harness(stub_servers) -> Callable[..., Harness]:
    """A Harness wired to the stub servers, with `model` playing every role; `config` overrides other Config fields.

    Tracing is off unless `langfuse` is given; Evidentrace export is off unless `evidentrace` is given.
    """

    def make(model: BaseChatModel, langfuse: Langfuse | None = None, **config: Any) -> Harness:
        config.setdefault("evidentrace", NullShipper)
        return Harness(
            Config(servers=stub_servers, model_factory=lambda _: model, langfuse=lambda: langfuse, **config)
        )

    return make
