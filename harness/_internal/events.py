import time
from collections.abc import Callable
from typing import Any

from contracts.events import Phase, PhaseName, _Event


class EventStream:
    """Stamps each event with `t` (ms since the stream started) and hands it to `on_event`."""

    def __init__(self, on_event: Callable[[Any], None] | None) -> None:
        self._on_event = on_event
        self._started = time.monotonic()
        self._phase: PhaseName | None = None

    def emit(self, event: type[_Event], **fields: Any) -> None:
        if self._on_event is None:
            return
        self._on_event(event(t=int((time.monotonic() - self._started) * 1000), **fields))

    def phase(self, phase: PhaseName) -> None:
        """Emits only on a change, so the gather_facts ⇄ tools loop reports `planning` once."""
        if phase != self._phase:
            self._phase = phase
            self.emit(Phase, phase=phase)
