from __future__ import annotations

import time
from dataclasses import dataclass, field

from .parser import parse_trigger


@dataclass(slots=True)
class HotkeyStateMachine:
    trigger: str | list[str]
    max_interval_ms: int = 350
    _sequence: list[str] = field(init=False)
    _position: int = field(default=0, init=False)
    _last_time: float | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self._sequence = parse_trigger(self.trigger) if isinstance(self.trigger, str) else list(self.trigger)
        if not self._sequence:
            raise ValueError("hotkey trigger must not be empty")

    def reset(self) -> None:
        self._position = 0
        self._last_time = None

    def feed_key(self, key: str, timestamp: float | None = None) -> bool:
        """Feed a normalized key tap. Return True when the trigger matches."""

        now = time.monotonic() if timestamp is None else timestamp
        max_interval = self.max_interval_ms / 1000.0
        expected = self._sequence[self._position]

        if self._last_time is not None and now - self._last_time > max_interval:
            self.reset()
            expected = self._sequence[0]

        if key == expected:
            self._position += 1
            self._last_time = now
            if self._position == len(self._sequence):
                self.reset()
                return True
            return False

        # Treat a key matching the first token as a restart of the sequence.
        if key == self._sequence[0]:
            self._position = 1
            self._last_time = now
        else:
            self.reset()
        return False
