from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from dictation.context.models import DictationContext


@dataclass(slots=True)
class Segment:
    start: float | None = None
    end: float | None = None
    text: str = ""


@dataclass(slots=True)
class Transcript:
    text: str
    language: str | None = None
    segments: list[Segment] = field(default_factory=list)
    metadata: dict[str, object] = field(default_factory=dict)


class Transcriber(Protocol):
    def warm_up(self) -> None:
        ...

    def transcribe(self, audio_path: Path, context: DictationContext | None = None) -> Transcript:
        ...
