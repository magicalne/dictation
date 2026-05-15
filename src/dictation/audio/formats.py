from __future__ import annotations

import math
import wave
from pathlib import Path


def generate_sine_wave_wav(
    path: Path | str,
    *,
    seconds: float = 1.0,
    sample_rate: int = 16000,
    frequency: float = 440.0,
    amplitude: float = 0.15,
    channels: int = 1,
) -> Path:
    """Generate a small deterministic WAV file for CLI/pipeline smoke tests."""

    out = Path(path).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    frame_count = max(1, int(seconds * sample_rate))
    max_i16 = 32767
    with wave.open(str(out), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        frames = bytearray()
        for i in range(frame_count):
            sample = int(max_i16 * amplitude * math.sin(2 * math.pi * frequency * i / sample_rate))
            b = sample.to_bytes(2, byteorder="little", signed=True)
            for _ in range(channels):
                frames.extend(b)
        wav.writeframes(bytes(frames))
    return out
