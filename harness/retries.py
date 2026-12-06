"""One retry for infrastructure failures, so that one glitch does not end a Run."""

import httpx
import ollama
from langchain_core.runnables import Runnable

MODEL_RETRY_WAIT_S = 2.0


def _model_glitch(error: BaseException) -> bool:
    if isinstance(error, ollama.ResponseError):
        return error.status_code >= 500
    return isinstance(error, (httpx.TimeoutException, httpx.ConnectError))


def with_model_retry(runnable: Runnable) -> Runnable:
    """Ollama 5xx or timeout: one retry after 2 s."""
    return runnable.with_retry(
        retry_if_exception_type=_model_glitch,
        stop_after_attempt=2,
        exponential_jitter_params={"initial": MODEL_RETRY_WAIT_S, "max": MODEL_RETRY_WAIT_S, "jitter": 0},
    )


def tool_glitch(payload: dict | None) -> bool:
    """`INTERNAL` from a server, or the server unreachable (no payload)."""
    return payload is None or payload.get("code") == "INTERNAL"


def model_error(error: Exception) -> dict:
    return {"failure": {"reason": "model_error", "detail": f"{type(error).__name__}: {error}"}}
