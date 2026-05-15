from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dictation.config import Config
from dictation.context.models import DictationContext
from dictation.service.pipeline import DictationResult
from dictation.service.session import DictationSession, SessionState


class FakeRecorder:
    def __init__(self) -> None:
        self.path = Path(tempfile.gettempdir()) / "dictation-session-feedback.wav"

    def start(self) -> Path:
        return self.path

    def stop(self) -> Path:
        return self.path


class FailingStopRecorder(FakeRecorder):
    def stop(self) -> Path:
        raise RuntimeError("no audio frames were captured")


class FakePipeline:
    def process_audio(
        self,
        audio_path: Path,
        *,
        insert: bool = True,  # noqa: ARG002
        delete_input_audio: bool = False,  # noqa: ARG002
        stage_callback=None,
    ) -> DictationResult:
        if callable(stage_callback):
            stage_callback("transcribing")
            stage_callback("correcting")
            if insert:
                stage_callback("inserting")
        return DictationResult(
            raw_text="hello",
            corrected_text="hello",
            inserted=False,
            context=DictationContext(),
            audio_path=str(audio_path),
        )


class FakeFeedback:
    def __init__(self) -> None:
        self.events: list[str] = []

    def play_start(self) -> None:
        self.events.append("start")

    def play_stop(self) -> None:
        self.events.append("stop")

    def play_error(self) -> None:
        self.events.append("error")


class FailingStartRecorder(FakeRecorder):
    def start(self) -> Path:
        raise RuntimeError("microphone not available")


class SessionFeedbackTests(unittest.TestCase):
    def test_start_and_stop_recording_play_feedback(self) -> None:
        feedback = FakeFeedback()
        session = DictationSession(
            Config(),
            pipeline=FakePipeline(),  # type: ignore[arg-type]
            recorder=FakeRecorder(),  # type: ignore[arg-type]
            feedback=feedback,  # type: ignore[arg-type]
        )
        session.start_recording()
        self.assertEqual(session.state, SessionState.RECORDING)
        result = session.stop_recording(insert=False)
        self.assertEqual(result.corrected_text, "hello")
        self.assertEqual(session.state, SessionState.IDLE)
        self.assertEqual(feedback.events, ["start", "stop"])
        self.assertIn("correcting", [event.type for event in session.events])

    def test_failed_stop_recovers_to_idle(self) -> None:
        session = DictationSession(
            Config(),
            pipeline=FakePipeline(),  # type: ignore[arg-type]
            recorder=FailingStopRecorder(),  # type: ignore[arg-type]
            feedback=FakeFeedback(),  # type: ignore[arg-type]
        )
        session.start_recording()
        with self.assertRaises(RuntimeError):
            session.stop_recording(insert=False)
        self.assertEqual(session.state, SessionState.IDLE)
        self.assertIn("no audio frames", session.last_error or "")
        self.assertIn("error", session.feedback.events)

    def test_toggle_failed_stop_recovers_to_idle_without_raising(self) -> None:
        session = DictationSession(
            Config(),
            pipeline=FakePipeline(),  # type: ignore[arg-type]
            recorder=FailingStopRecorder(),  # type: ignore[arg-type]
            feedback=FakeFeedback(),  # type: ignore[arg-type]
        )
        session.start_recording()
        session.toggle()
        self.assertEqual(session.state, SessionState.IDLE)
        self.assertIn("no audio frames", session.last_error or "")
        self.assertIn("error", session.feedback.events)

    def test_failed_start_recovers_to_idle_and_records_error(self) -> None:
        feedback = FakeFeedback()
        session = DictationSession(
            Config(),
            pipeline=FakePipeline(),  # type: ignore[arg-type]
            recorder=FailingStartRecorder(),  # type: ignore[arg-type]
            feedback=feedback,  # type: ignore[arg-type]
        )
        with self.assertRaises(RuntimeError):
            session.start_recording()
        self.assertEqual(session.state, SessionState.IDLE)
        self.assertIn("microphone not available", session.last_error or "")
        self.assertEqual(feedback.events, ["error"])


if __name__ == "__main__":
    unittest.main()
