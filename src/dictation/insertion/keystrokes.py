from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass

from dictation.config import InsertionConfig

from .base import InsertionError


@dataclass(slots=True)
class KeystrokeInserter:
    """Slow fallback inserter using AppleScript keystrokes."""

    config: InsertionConfig

    def insert(self, text: str) -> None:
        delay = max(0, self.config.typing_interval_ms) / 1000.0
        try:
            if delay == 0:
                _keystroke(text)
            else:
                for ch in text:
                    _keystroke(ch)
                    time.sleep(delay)
        except Exception as exc:
            raise InsertionError(f"keystroke insertion failed: {exc}") from exc


def _keystroke(text: str) -> None:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    script = f'tell application "System Events" to keystroke "{escaped}"'
    subprocess.run(["osascript", "-e", script], check=True, capture_output=True)
