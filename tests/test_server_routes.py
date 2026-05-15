from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dictation.context.models import DictationContext
from dictation.service.pipeline import DictationResult
from dictation.server.routes import RouteError, Router


class FakeSession:
    def __init__(self) -> None:
        self.started = False

    def status(self) -> dict[str, object]:
        return {"state": "idle"}

    def start_recording(self) -> Path:
        raise RuntimeError("cannot start recording while state is recording")

    def stop_recording(self, *, insert: bool = True) -> DictationResult:  # noqa: ARG002
        raise RuntimeError("cannot stop recording while state is idle")


class FakePipeline:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.inserter = self

    def process_audio(self, audio_path: Path, *, insert: bool = False, delete_input_audio: bool = False):
        self.calls.append(
            {
                "audio_path": audio_path,
                "insert": insert,
                "delete_input_audio": delete_input_audio,
                "exists_during_call": audio_path.exists(),
            }
        )
        return DictationResult(
            raw_text="hello",
            corrected_text="hello",
            inserted=False,
            context=DictationContext(),
            audio_path=str(audio_path),
        )

    def process_text(self, text: str, *, insert: bool = False):  # noqa: ARG002
        return DictationResult(raw_text=text, corrected_text=text, inserted=False, context=DictationContext())

    def insert(self, text: str) -> None:  # noqa: ARG002
        return None


class RouterTests(unittest.TestCase):
    def test_invalid_record_start_returns_conflict(self) -> None:
        router = Router(FakeSession(), FakePipeline())
        with self.assertRaises(RouteError) as ctx:
            router.handle_post("/record/start", b"", {})
        self.assertEqual(ctx.exception.status, 409)

    def test_invalid_record_stop_returns_conflict(self) -> None:
        router = Router(FakeSession(), FakePipeline())
        with self.assertRaises(RouteError) as ctx:
            router.handle_post("/record/stop", b'{"insert":false}', {"content-type": "application/json"})
        self.assertEqual(ctx.exception.status, 409)

    def test_raw_audio_upload_marks_temp_file_for_cleanup(self) -> None:
        pipeline = FakePipeline()
        router = Router(FakeSession(), pipeline)
        status, payload = router.handle_post("/transcribe", b"fake-wav-bytes", {"content-type": "audio/wav"})
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(len(pipeline.calls), 1)
        self.assertTrue(pipeline.calls[0]["delete_input_audio"])
        self.assertTrue(pipeline.calls[0]["exists_during_call"])

    def test_json_audio_path_is_not_marked_for_cleanup(self) -> None:
        pipeline = FakePipeline()
        router = Router(FakeSession(), pipeline)
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "input.wav"
            audio.write_bytes(b"RIFFfake")
            body = ('{"path": "%s", "insert": false}' % audio).encode("utf-8")
            status, payload = router.handle_post("/transcribe", body, {"content-type": "application/json"})
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(len(pipeline.calls), 1)
        self.assertFalse(pipeline.calls[0]["delete_input_audio"])


if __name__ == "__main__":
    unittest.main()
