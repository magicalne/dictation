from __future__ import annotations

import shutil
import tempfile
import unittest
import wave
from pathlib import Path

from dictation.audio.ffmpeg import FFmpegPreprocessor
from dictation.audio.formats import generate_sine_wave_wav
from dictation.config import AudioConfig


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class FFmpegPreprocessorTests(unittest.TestCase):
    def test_ffmpeg_normalizes_to_configured_wav(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = generate_sine_wave_wav(Path(tmp) / "input.wav", sample_rate=8000, channels=1)
            pre = FFmpegPreprocessor(AudioConfig(ffmpeg_sample_rate=16000, ffmpeg_channels=1))
            output = pre.preprocess(source)
            self.assertTrue(output.exists())
            with wave.open(str(output), "rb") as wav:
                self.assertEqual(wav.getframerate(), 16000)
                self.assertEqual(wav.getnchannels(), 1)


if __name__ == "__main__":
    unittest.main()
