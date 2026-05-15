from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dictation.audio.recorder import RecorderError, SoundDeviceRecorder
from dictation.config import AudioConfig


class FakeStream:
    def __init__(self) -> None:
        self.stop_calls = 0
        self.close_calls = 0

    def stop(self) -> None:
        self.stop_calls += 1

    def close(self) -> None:
        self.close_calls += 1


class RecorderTests(unittest.TestCase):
    def test_auto_stop_makes_next_stop_idempotently_return_completed_path(self) -> None:
        callbacks: list[str] = []
        recorder = SoundDeviceRecorder(AudioConfig(), on_auto_stop=lambda: callbacks.append("done"))
        stream = FakeStream()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recording.wav"
            recorder._stream = stream  # noqa: SLF001
            recorder._path = path  # noqa: SLF001
            recorder._write_wav = lambda output: output.write_bytes(b"RIFF")  # type: ignore[method-assign]  # noqa: SLF001

            recorder._auto_stop()  # noqa: SLF001

            self.assertEqual(callbacks, ["done"])
            self.assertFalse(recorder.is_recording)
            self.assertTrue(recorder.has_completed_recording)
            self.assertTrue(path.exists())
            self.assertEqual(stream.stop_calls, 1)
            self.assertEqual(stream.close_calls, 1)

            self.assertEqual(recorder.stop(), path)
            self.assertFalse(recorder.has_completed_recording)
            with self.assertRaises(RecorderError):
                recorder.stop()


if __name__ == "__main__":
    unittest.main()
