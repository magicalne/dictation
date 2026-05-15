from __future__ import annotations

from typing import Protocol

from .models import DictationContext


class ContextCollector(Protocol):
    def collect(self) -> DictationContext:
        ...
