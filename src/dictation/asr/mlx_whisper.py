from __future__ import annotations

import importlib
import shutil
import wave
from pathlib import Path
from typing import Any

from dictation.config import ASRConfig
from dictation.context.models import DictationContext
from dictation.logging import get_logger

from .base import Segment, Transcript
from .context_prompt import build_whisper_initial_prompt
from .guards import clean_transcript

log = get_logger(__name__)


class MLXWhisperTranscriber:
    def __init__(self, config: ASRConfig):
        self.config = config
        self._warmed_up = False

    def warm_up(self) -> None:
        """Load the MLX Whisper model weights before the first dictation.

        mlx-whisper caches the loaded model in its ModelHolder. Calling that
        cache explicitly at app startup avoids the first hotkey dictation paying
        the model-load/download cost during transcription.
        """

        if self._warmed_up:
            log.debug("mlx-whisper model already preloaded: %s", self.config.model)
            return
        try:
            import mlx.core as mx  # type: ignore

            transcribe_module = importlib.import_module("mlx_whisper.transcribe")
        except Exception as exc:  # pragma: no cover - depends on optional package/platform
            raise RuntimeError("mlx-whisper is not installed; run `uv sync --extra asr`") from exc

        dtype = mx.float16
        log.info("preloading mlx-whisper model: model=%s dtype=float16", self.config.model)
        transcribe_module.ModelHolder.get_model(self.config.model, dtype)
        self._warmed_up = True
        log.info("mlx-whisper model preloaded: model=%s", self.config.model)

    def transcribe(self, audio_path: Path, context: DictationContext | None = None) -> Transcript:
        audio = Path(audio_path).expanduser()
        if not audio.exists():
            raise FileNotFoundError(audio)
        try:
            import mlx_whisper  # type: ignore
        except Exception as exc:  # pragma: no cover - depends on optional package/platform
            raise RuntimeError("mlx-whisper is not installed; run `uv sync --extra asr`") from exc

        if self.config.preload_model and not self._warmed_up:
            log.warning("mlx-whisper model was not preloaded before transcribe; loading now")
            self.warm_up()

        kwargs = self._transcribe_kwargs(context)

        audio_input: str | Any = str(audio)
        if shutil.which("ffmpeg") is None and audio.suffix.lower() == ".wav":
            audio_input = _read_wav_mono_float32(audio)
        try:
            log.info(
                "running mlx-whisper: model=%s language=%s task=%s audio=%s",
                self.config.model,
                kwargs.get("language", "auto"),
                self.config.task,
                audio,
            )
            result = mlx_whisper.transcribe(audio_input, **kwargs)
        except FileNotFoundError as exc:
            if getattr(exc, "filename", None) == "ffmpeg":
                raise RuntimeError(
                    "mlx-whisper requires ffmpeg for this audio format. "
                    "Install ffmpeg (`brew install ffmpeg`) or provide a 16 kHz PCM WAV file."
                ) from exc
            raise
        transcript = _parse_result(result)
        return clean_transcript(transcript, prompt_context=kwargs.get("initial_prompt"))

    def _transcribe_kwargs(self, context: DictationContext | None) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "path_or_hf_repo": self.config.model,
            "task": self.config.task,
            "temperature": _parse_temperature(self.config.temperature),
            "condition_on_previous_text": self.config.condition_on_previous_text,
            "word_timestamps": self.config.word_timestamps,
            "verbose": self.config.verbose,
            "compression_ratio_threshold": self.config.compression_ratio_threshold,
            "logprob_threshold": self.config.logprob_threshold,
            "no_speech_threshold": self.config.no_speech_threshold,
        }
        if self.config.language and self.config.language != "auto":
            kwargs["language"] = self.config.language
        prompt = build_whisper_initial_prompt(self.config, context)
        if prompt:
            kwargs["initial_prompt"] = prompt
        if self.config.hallucination_silence_threshold > 0:
            kwargs["hallucination_silence_threshold"] = self.config.hallucination_silence_threshold
        return kwargs


class MockTranscriber:
    """Deterministic transcriber for tests and smoke checks."""

    def __init__(self, text: str | None = None):
        self.text = text

    def warm_up(self) -> None:
        return None

    def transcribe(self, audio_path: Path, context: DictationContext | None = None) -> Transcript:  # noqa: ARG002
        path = Path(audio_path)
        text = self.text or f"mock transcript from {path.name}"
        return Transcript(text=text, language="mock", metadata={"path": str(path)})


def create_transcriber(config: ASRConfig, *, force_mock: bool = False):
    provider = config.provider.lower()
    if force_mock or provider == "mock":
        return MockTranscriber()
    if provider == "mlx-whisper":
        return MLXWhisperTranscriber(config)
    if provider in {"mlx-qwen3-asr", "qwen3-asr", "qwen3"}:
        from .qwen3_asr import Qwen3ASRTranscriber

        return Qwen3ASRTranscriber(config)
    raise ValueError(f"Unsupported ASR provider: {config.provider}")


def _parse_temperature(value: str | float | int) -> float | tuple[float, ...]:
    if isinstance(value, int | float):
        return float(value)
    text = str(value).strip()
    if not text:
        return 0.0
    if "," in text:
        return tuple(float(part.strip()) for part in text.split(",") if part.strip())
    return float(text)


def _read_wav_mono_float32(path: Path):
    try:
        import numpy as np  # type: ignore
    except Exception as exc:  # pragma: no cover - numpy is an mlx-whisper dependency in real runs
        raise RuntimeError("numpy is required for WAV fallback when ffmpeg is not installed") from exc

    with wave.open(str(path), "rb") as wav:
        channels = wav.getnchannels()
        sample_width = wav.getsampwidth()
        frame_rate = wav.getframerate()
        frames = wav.readframes(wav.getnframes())
    if frame_rate != 16000:
        raise RuntimeError(
            f"ffmpeg is not installed and WAV sample rate is {frame_rate}; "
            "provide 16 kHz PCM WAV or install ffmpeg (`brew install ffmpeg`)"
        )
    if sample_width == 2:
        data = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    elif sample_width == 4:
        data = np.frombuffer(frames, dtype="<i4").astype(np.float32) / 2147483648.0
    elif sample_width == 1:
        data = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise RuntimeError(f"unsupported WAV sample width without ffmpeg: {sample_width} bytes")
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return data


def _parse_result(result: Any) -> Transcript:
    if isinstance(result, str):
        return Transcript(text=result.strip())
    if not isinstance(result, dict):
        return Transcript(text=str(result).strip(), metadata={"raw_result_type": type(result).__name__})

    text = str(result.get("text", "")).strip()
    language = result.get("language")
    segments: list[Segment] = []
    for item in result.get("segments") or []:
        if isinstance(item, dict):
            segments.append(
                Segment(
                    start=_float_or_none(item.get("start")),
                    end=_float_or_none(item.get("end")),
                    text=str(item.get("text", "")).strip(),
                )
            )
    metadata = {k: v for k, v in result.items() if k not in {"text", "language", "segments"}}
    return Transcript(text=text, language=str(language) if language else None, segments=segments, metadata=metadata)


def _float_or_none(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None
