from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(slots=True)
class Event:
    type: str
    message: str
    timestamp: str

    @classmethod
    def now(cls, type: str, message: str) -> "Event":
        return cls(type=type, message=message, timestamp=datetime.now(timezone.utc).isoformat())
