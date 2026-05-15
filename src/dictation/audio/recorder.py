from __future__ import annotations

import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Any, Callable

from dictation.config import AudioConfig


class RecorderError(RuntimeError):
    pass


class SoundDeviceRecorder:
    """Microphone recorder backed by sounddevice.

    Optional dependencies are imported lazily so tests and non-audio commands run
    without native audio packages installed.
    """

    def __init__(self, config: AudioConfig, on_auto_stop: Callable[[], None] | None = None):
        self.config = config
        self.on_auto_stop = on_auto_stop
        self._stream: Any | None = None
        self._frames: list[Any] = []
        self._started_at: float | None = None
        self._lock = threading.Lock()
        self._stop_timer: threading.Timer | None = None
        self._path: Path | None = None
        self._completed_path: Path | None = None

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._stream is not None

    @property
    def has_completed_recording(self) -> bool:
        with self._lock:
            return self._completed_path is not None

    def start(self, path: Path | str | None = None) -> Path:
        with self._lock:
            if self._stream is not None:
                raise RecorderError("recording already in progress")
            if self._completed_path is not None:
                raise RecorderError("previous recording has not been consumed yet")
            try:
                import sounddevice as sd  # type: ignore
            except Exception as exc:  # pragma: no cover - depends on optional package
                raise RecorderError("sounddevice is not installed; run `uv sync --extra audio`") from exc

            self._frames = []
            self._started_at = time.monotonic()
            if path is None:
                fd, name = tempfile.mkstemp(prefix="dictation-recording-", suffix=".wav")
                Path(name).unlink(missing_ok=True)
                try:
                    import os

                    os.close(fd)
                except Exception:
                    pass
                self._path = Path(name)
            else:
                self._path = Path(path).expanduser()
                self._path.parent.mkdir(parents=True, exist_ok=True)

            def callback(indata: Any, frames: int, time_info: Any, status: Any) -> None:  # noqa: ARG001
                if status:
                    # Keep recording; status is surfaced by sounddevice as warnings.
                    pass
                self._frames.append(indata.copy())

            device = None if self.config.input_device == "default" else self.config.input_device
            self._stream = sd.InputStream(
                samplerate=self.config.sample_rate,
                channels=self.config.channels,
                device=device,
                dtype="float32",
                callback=callback,
            )
            self._stream.start()
            self._stop_timer = threading.Timer(self.config.max_record_seconds, self._auto_stop)
            self._stop_timer.daemon = True
            self._stop_timer.start()
            return self._path

    def stop(self) -> Path:
        with self._lock:
            if self._completed_path is not None:
                path = self._completed_path
                self._completed_path = None
                return path
            if self._stream is None or self._path is None:
                raise RecorderError("no recording in progress")
            return self._stop_active_recording_locked(mark_completed=False)

    def record_for_duration(self, seconds: float, path: Path | str | None = None) -> Path:
        self.start(path)
        deadline = time.monotonic() + max(0.0, seconds)
        try:
            while True:
                if time.monotonic() >= deadline:
                    break
                if self.has_completed_recording:
                    break
                remaining = max(0.0, deadline - time.monotonic())
                time.sleep(min(0.05, remaining or 0.05))
        except BaseException:
            try:
                self.stop()
            finally:
                raise
        return self.stop()

    def _auto_stop(self) -> None:
        callback: Callable[[], None] | None = None
        try:
            with self._lock:
                if self._stream is None or self._path is None:
                    return
                self._stop_active_recording_locked(mark_completed=True)
                callback = self.on_auto_stop
        except Exception:
            return
        if callback is not None:
            try:
                callback()
            except Exception:
                pass

    def _stop_active_recording_locked(self, *, mark_completed: bool) -> Path:
        stream = self._stream
        path = self._path
        if stream is None or path is None:
            raise RecorderError("no recording in progress")

        self._stream = None
        if self._stop_timer:
            self._stop_timer.cancel()
            self._stop_timer = None

        try:
            stream.stop()
            stream.close()
        finally:
            self._write_wav(path)
            self._path = None
            self._started_at = None
            self._frames = []
            if mark_completed:
                self._completed_path = path
        return path

    def _write_wav(self, path: Path) -> None:
        try:
            import numpy as np  # type: ignore
        except Exception as exc:  # pragma: no cover - depends on optional package
            raise RecorderError("numpy is not installed; run `uv sync --extra audio`") from exc

        if not self._frames:
            raise RecorderError("no audio frames were captured")
        data = np.concatenate(self._frames, axis=0)
        data = np.clip(data, -1.0, 1.0)
        pcm = (data * 32767).astype(np.int16)
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(self.config.channels)
            wav.setsampwidth(2)
            wav.setframerate(self.config.sample_rate)
            wav.writeframes(pcm.tobytes())
