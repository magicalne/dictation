from __future__ import annotations

from typing import Protocol

from dictation.context.models import DictationContext


class CorrectionError(RuntimeError):
    pass


class Corrector(Protocol):
    def correct(self, raw_text: str, context: DictationContext | None = None) -> str:
        ...
