from __future__ import annotations

from .models import DictationContext


class NoopContextCollector:
    def collect(self) -> DictationContext:
        return DictationContext()
