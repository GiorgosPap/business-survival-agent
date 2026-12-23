"""One retry for infrastructure failures, so that one glitch does not end a Run."""

import httpx
import ollama
from langchain_core.runnables import Runnable

from harness._internal.failures import failed

MODEL_RETRY_WAIT_S = 2.0


def _model_glitch(error: BaseException) -> bool:
    if isinstance(error, ollama.ResponseError):
        return error.status_code >= 500
    return isinstance(error, (httpx.TimeoutException, httpx.ConnectError))


def with_model_retry(runnable: Runnable) -> Runnable:
    return runnable.with_retry(
        retry_if_exception_type=_model_glitch,
        stop_after_attempt=2,
        exponential_jitter_params={"initial": MODEL_RETRY_WAIT_S, "max": MODEL_RETRY_WAIT_S, "jitter": 0},
    )


def tool_glitch(payload: dict) -> bool:
    return payload.get("code") == "INTERNAL"


def model_error(error: Exception) -> dict:
    return failed("model_error", f"{type(error).__name__}: {error}")
