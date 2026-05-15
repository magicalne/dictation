from __future__ import annotations

import math
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path

from dictation.config import AudioConfig
from dictation.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class AudioStats:
    duration_seconds: float
    rms: float
    peak: float
    frame_count: int
    sample_rate: int
    channels: int


def wav_audio_stats(path: Path | str) -> AudioStats | None:
    """Return simple normalized amplitude stats for PCM WAV files.

    Returns None when the file is not a readable PCM WAV. Callers should treat
    None as "unknown" rather than silence so optional dependencies/formats can
    still degrade gracefully.
    """

    source = Path(path).expanduser()
    try:
        with wave.open(str(source), "rb") as wav:
            channels = wav.getnchannels()
            sample_width = wav.getsampwidth()
            sample_rate = wav.getframerate()
            frame_count = wav.getnframes()
            frames = wav.readframes(frame_count)
    except (wave.Error, OSError, EOFError) as exc:
        log.debug("could not read WAV stats for %s: %s", source, exc)
        return None

    if frame_count <= 0 or sample_rate <= 0 or channels <= 0:
        return AudioStats(0.0, 0.0, 0.0, max(frame_count, 0), max(sample_rate, 0), max(channels, 0))
    if not frames:
        return AudioStats(frame_count / sample_rate, 0.0, 0.0, frame_count, sample_rate, channels)

    try:
        samples, full_scale = _pcm_samples(frames, sample_width)
    except ValueError as exc:
        log.debug("unsupported WAV sample format for silence stats: %s", exc)
        return None
    if not samples:
        return AudioStats(frame_count / sample_rate, 0.0, 0.0, frame_count, sample_rate, channels)

    total_sq = 0.0
    peak = 0.0
    for sample in samples:
        normalized = float(sample) / full_scale
        abs_value = abs(normalized)
        peak = max(peak, abs_value)
        total_sq += normalized * normalized
    rms = math.sqrt(total_sq / len(samples))
    return AudioStats(
        duration_seconds=frame_count / sample_rate,
        rms=rms,
        peak=peak,
        frame_count=frame_count,
        sample_rate=sample_rate,
        channels=channels,
    )


def is_likely_silent(path: Path | str, config: AudioConfig) -> bool:
    if not config.silence_detection:
        return False
    stats = wav_audio_stats(path)
    if stats is None:
        return False
    silent = stats.rms <= config.silence_rms_threshold and stats.peak <= config.silence_peak_threshold
    log.debug(
        "audio silence stats: path=%s duration=%.3fs rms=%.6f peak=%.6f silent=%s",
        path,
        stats.duration_seconds,
        stats.rms,
        stats.peak,
        silent,
    )
    return silent


def audio_duration_seconds(path: Path | str) -> float | None:
    stats = wav_audio_stats(path)
    return None if stats is None else stats.duration_seconds


def _pcm_samples(frames: bytes, sample_width: int) -> tuple[list[int] | array, float]:
    if sample_width == 1:
        return [byte - 128 for byte in frames], 128.0
    if sample_width == 2:
        values = array("h")
        values.frombytes(frames)
        return values, 32768.0
    if sample_width == 4:
        values = array("i")
        values.frombytes(frames)
        return values, 2147483648.0
    raise ValueError(f"{sample_width} byte samples are not supported")
