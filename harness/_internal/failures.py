from pydantic import BaseModel

from contracts import FailureReason


class Failure(BaseModel):
    reason: FailureReason
    detail: str | list[str] | None = None


def failed(reason: FailureReason, detail: str | list[str] | None = None) -> dict:
    """The graph-state update that ends a Run as a couldn't-finish."""
    return {"failure": Failure(reason=reason, detail=detail).model_dump()}
