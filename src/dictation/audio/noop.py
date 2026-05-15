from __future__ import annotations

from pathlib import Path


class NoopAudioPreprocessor:
    def preprocess(self, audio_path: Path | str) -> Path:
        return Path(audio_path).expanduser()
