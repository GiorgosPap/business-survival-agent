from typing import Any


class InMemoryShipper:
    """Keeps every shipped Evidentrace trace in memory."""

    def __init__(self) -> None:
        self.traces: list[dict[str, Any]] = []

    def ship(self, trace: dict[str, Any]) -> None:
        self.traces.append(trace)


class BrokenShipper:
    def ship(self, trace: dict[str, Any]) -> None:
        raise ConnectionError("Evidentrace is down")
