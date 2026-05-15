from __future__ import annotations

import threading
from collections import deque
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path

from dictation.audio.recorder import SoundDeviceRecorder
from dictation.config import Config
from dictation.feedback.sound import SoundFeedback
from dictation.logging import get_logger

from .events import Event
from .pipeline import DictationPipeline, DictationResult

log = get_logger(__name__)


class SessionState(StrEnum):
    IDLE = "idle"
    RECORDING = "recording"
    TRANSCRIBING = "transcribing"
    CORRECTING = "correcting"
    INSERTING = "inserting"
    ERROR = "error"


@dataclass(slots=True)
class DictationSession:
    config: Config
    pipeline: DictationPipeline | None = None
    recorder: SoundDeviceRecorder | None = None
    feedback: SoundFeedback | None = None
    state: SessionState = SessionState.IDLE
    last_error: str | None = None
    last_result: DictationResult | None = None
    events: deque[Event] = field(default_factory=lambda: deque(maxlen=100))
    _lock: threading.RLock = field(default_factory=threading.RLock)
    _current_audio_path: Path | None = None

    def __post_init__(self) -> None:
        if self.pipeline is None:
            self.pipeline = DictationPipeline(self.config)
        if self.recorder is None:
            self.recorder = SoundDeviceRecorder(self.config.audio)
        if self.feedback is None:
            self.feedback = SoundFeedback(self.config.feedback)

    def status(self) -> dict[str, object]:
        with self._lock:
            return {
                "state": self.state.value,
                "last_error": self.last_error,
                "last_result": self.last_result.to_dict() if self.last_result else None,
                "events": [asdict(event) for event in list(self.events)[-20:]],
            }

    def start_recording(self) -> Path:
        with self._lock:
            if self.state != SessionState.IDLE:
                raise RuntimeError(f"cannot start recording while state is {self.state.value}")
            recorder = self.recorder
            if recorder is None:
                raise RuntimeError("session recorder is not configured")
            try:
                path = recorder.start()
            except Exception as exc:
                self._current_audio_path = None
                self._fail(exc)
                self._set_state(SessionState.IDLE, "recording failed to start; recovered to idle")
                raise
            self._current_audio_path = path
            self._set_state(SessionState.RECORDING, f"recording started: {path}")
            self._play_start_feedback()
            return path

    def stop_recording(self, *, insert: bool = True) -> DictationResult:
        with self._lock:
            if self.state != SessionState.RECORDING:
                raise RuntimeError(f"cannot stop recording while state is {self.state.value}")
            recorder = self.recorder
            if recorder is None:
                raise RuntimeError("session recorder is not configured")
            try:
                audio_path = recorder.stop()
                self._current_audio_path = audio_path
                self._set_state(SessionState.TRANSCRIBING, f"recording stopped: {audio_path}")
                self._play_stop_feedback()
            except Exception as exc:
                self._current_audio_path = None
                self._fail(exc)
                self._set_state(SessionState.IDLE, "recording failed; recovered to idle")
                raise

        try:
            pipeline = self.pipeline
            if pipeline is None:
                raise RuntimeError("session pipeline is not configured")
            result = pipeline.process_audio(
                audio_path,
                insert=insert,
                delete_input_audio=True,
                stage_callback=self._handle_pipeline_stage,
            )
            with self._lock:
                self.last_result = result
                self.last_error = None
                self._current_audio_path = None
                self._set_state(SessionState.IDLE, "dictation complete")
            return result
        except Exception as exc:
            with self._lock:
                self._current_audio_path = None
                self._fail(exc)
                self._set_state(SessionState.IDLE, "recovered to idle after error")
            raise

    def toggle(self) -> None:
        with self._lock:
            state = self.state
        try:
            if state == SessionState.IDLE:
                self.start_recording()
            elif state == SessionState.RECORDING:
                self.stop_recording(insert=True)
            else:
                log.warning("toggle ignored while state=%s", state.value)
        except Exception as exc:
            # start/stop_recording already records detailed state/error logs.
            # Do not re-raise into Quartz's event callback thread.
            log.error("toggle failed: %s", exc)

    def _handle_pipeline_stage(self, stage: str) -> None:
        mapping = {
            "transcribing": (SessionState.TRANSCRIBING, "transcribing audio"),
            "correcting": (SessionState.CORRECTING, "correcting transcript"),
            "inserting": (SessionState.INSERTING, "inserting text"),
        }
        update = mapping.get(stage)
        if update is None:
            return
        state, message = update
        with self._lock:
            self._set_state_if_changed(state, message)

    def _play_start_feedback(self) -> None:
        if self.feedback is not None:
            self.feedback.play_start()

    def _play_stop_feedback(self) -> None:
        if self.feedback is not None:
            self.feedback.play_stop()

    def _play_error_feedback(self) -> None:
        if not self.config.error_handling.notify_on_error:
            return
        play_error = getattr(self.feedback, "play_error", None)
        if callable(play_error):
            play_error()

    def _set_state(self, state: SessionState, message: str) -> None:
        self.state = state
        self.events.append(Event.now(state.value, message))
        log.info("session state=%s %s", state.value, message)

    def _set_state_if_changed(self, state: SessionState, message: str) -> None:
        if self.state == state:
            return
        self._set_state(state, message)

    def _fail(self, exc: BaseException) -> None:
        self.state = SessionState.ERROR
        self.last_error = str(exc)
        self.events.append(Event.now("error", str(exc)))
        self._play_error_feedback()
        log.exception("dictation session failed")
