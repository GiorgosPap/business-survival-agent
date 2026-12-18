"""The Run's event stream (#29): one format for the live SSE view and the saved replay."""

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from contracts.errors import ToolError

FailureReason = Literal[
    "tool_calls", "time", "tokens", "cost", "invalid_answer", "model_error", "tool_unavailable", "harness_error"
]
PhaseName = Literal["planning", "writing", "checking"]


class _Event(BaseModel):
    t: int = Field(description="ms since run_started")


class RunStarted(_Event):
    type: Literal["run_started"] = "run_started"
    run_id: str
    thread_id: str
    question: str
    as_of: date


class Phase(_Event):
    type: Literal["phase"] = "phase"
    phase: PhaseName


class ToolCall(_Event):
    type: Literal["tool_call"] = "tool_call"
    id: str
    server: str
    tool: str
    args: dict[str, Any]


class ToolOk(BaseModel):
    result: dict[str, Any]
    ui: dict[str, Any] | None = None


class ToolResult(_Event):
    type: Literal["tool_result"] = "tool_result"
    id: str
    ms: int
    ok: ToolOk | None = None
    error: ToolError | None = None


class AnswerEvent(_Event):
    type: Literal["answer"] = "answer"
    answer: dict[str, Any] = Field(description="the Answer (#11) as JSON")
    trace_url: str | None = Field(None, description="the Run's trace in Langfuse, when tracing is on")


class RunFailed(_Event):
    type: Literal["run_failed"] = "run_failed"
    reason: FailureReason
    detail: str | list[str] | None = None


Event = Annotated[
    RunStarted | Phase | ToolCall | ToolResult | AnswerEvent | RunFailed, Field(discriminator="type")
]
