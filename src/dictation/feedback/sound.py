from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from dictation.config import FeedbackConfig
from dictation.logging import get_logger

log = get_logger(__name__)


@dataclass(slots=True)
class SoundFeedback:
    config: FeedbackConfig

    def play_start(self) -> None:
        self.play(self.config.start_sound, label="start")

    def play_stop(self) -> None:
        self.play(self.config.stop_sound, label="stop")

    def play_error(self) -> None:
        self.play(self.config.error_sound, label="error")

    def play(self, sound: str, *, label: str = "sound") -> None:
        if not self.config.enabled:
            log.debug("sound feedback disabled; skipped %s sound", label)
            return
        try:
            _play_sound(sound, volume=self.config.volume, async_playback=self.config.async_playback)
            log.info("sound feedback played: %s sound=%s", label, sound)
        except Exception as exc:
            log.warning("sound feedback failed for %s sound=%s: %s", label, sound, exc)


def _play_sound(sound: str, *, volume: float, async_playback: bool) -> None:
    path = Path(sound).expanduser()
    afplay = shutil.which("afplay")
    if path.exists() and afplay:
        cmd = [afplay, "-v", str(max(0.0, volume)), str(path)]
        if async_playback:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
        else:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
        return

    # Fallback works on macOS even if the configured sound file is missing.
    script = "beep 1"
    if async_playback:
        subprocess.Popen(["osascript", "-e", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
    else:
        subprocess.run(["osascript", "-e", script], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
