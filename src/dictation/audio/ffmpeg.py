from __future__ import annotations

import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from dictation.config import AudioConfig
from dictation.logging import get_logger

log = get_logger(__name__)


class FFmpegError(RuntimeError):
    pass


@dataclass(slots=True)
class FFmpegPreprocessor:
    """Normalize input audio through ffmpeg before ASR.

    mlx-whisper can call ffmpeg internally, but doing it explicitly makes the
    audio path predictable and gives users one place to tune sample rate,
    channel count, and extra ffmpeg filters/options.
    """

    config: AudioConfig

    def preprocess(self, audio_path: Path | str) -> Path:
        source = Path(audio_path).expanduser()
        if not self.config.preprocess_with_ffmpeg:
            log.debug("ffmpeg preprocessing disabled; using audio as-is: %s", source)
            return source
        if not source.exists():
            raise FileNotFoundError(source)
        ffmpeg = shutil.which(self.config.ffmpeg_path) or shutil.which("ffmpeg")
        if ffmpeg is None:
            raise FFmpegError(
                "ffmpeg preprocessing is enabled but ffmpeg was not found. "
                "Install it with `brew install ffmpeg` or set audio.preprocess_with_ffmpeg=false."
            )

        fd, tmp_name = tempfile.mkstemp(prefix="dictation-ffmpeg-", suffix=".wav")
        Path(tmp_name).unlink(missing_ok=True)
        try:
            import os

            os.close(fd)
        except Exception:
            pass

        output = Path(tmp_name)
        cmd = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-ac",
            str(self.config.ffmpeg_channels),
            "-ar",
            str(self.config.ffmpeg_sample_rate),
        ]
        if self.config.ffmpeg_extra_args.strip():
            cmd.extend(shlex.split(self.config.ffmpeg_extra_args))
        cmd.extend(["-f", "wav", str(output)])

        log.info(
            "preprocessing audio with ffmpeg: input=%s output=%s sample_rate=%s channels=%s extra_args=%r",
            source,
            output,
            self.config.ffmpeg_sample_rate,
            self.config.ffmpeg_channels,
            self.config.ffmpeg_extra_args,
        )
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            output.unlink(missing_ok=True)
            detail = (proc.stderr or proc.stdout or "ffmpeg failed").strip()
            raise FFmpegError(detail)
        return output
