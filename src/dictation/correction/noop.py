from __future__ import annotations

from dictation.context.models import DictationContext


class NoopCorrector:
    def correct(self, raw_text: str, context: DictationContext | None = None) -> str:  # noqa: ARG002
        return raw_text
