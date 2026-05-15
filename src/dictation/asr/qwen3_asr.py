from __future__ import annotations

import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any

from dictation.config import ASRConfig
from dictation.context.models import DictationContext
from dictation.logging import get_logger

from .base import Segment, Transcript
from .context_prompt import build_qwen_context
from .guards import clean_transcript

log = get_logger(__name__)


class Qwen3ASRTranscriber:
    """ASR provider backed by mlx-qwen3-asr.

    The provider uses mlx-qwen3-asr's Session API so the model/tokenizer stay
    loaded across repeated dictations. MLX resources are thread-sensitive, so
    the warm-up session is reused only on the thread that created it; if a local
    HTTP request transcribes on a different thread, a thread-local session is
    created for that thread with an explicit warning.
    """

    def __init__(self, config: ASRConfig):
        self.config = config
        self._session: Any | None = None
        self._owner_thread_id: int | None = None
        self._thread_local = threading.local()

    def warm_up(self) -> None:
        self._session = self._create_session()
        self._owner_thread_id = threading.get_ident()
        log.info("mlx-qwen3-asr model preloaded: model=%s", self.config.model)

    def transcribe(self, audio_path: Path, context: DictationContext | None = None) -> Transcript:
        audio = Path(audio_path).expanduser()
        if not audio.exists():
            raise FileNotFoundError(audio)
        session = self._session_for_current_thread()
        kwargs = self._transcribe_kwargs(context)
        log.info(
            "running mlx-qwen3-asr: model=%s language=%s audio=%s",
            self.config.model,
            kwargs.get("language") or "auto",
            audio,
        )
        result = session.transcribe(str(audio), **kwargs)
        transcript = _parse_qwen_result(result)
        return clean_transcript(transcript, prompt_context=kwargs.get("context"))

    def _create_session(self):
        try:
            import mlx.core as mx  # type: ignore
            from mlx_qwen3_asr import Session  # type: ignore
        except Exception as exc:  # pragma: no cover - optional dependency/platform
            raise RuntimeError(
                "mlx-qwen3-asr is not installed; run `uv sync --extra qwen3-asr` "
                "or `uv sync --extra all`"
            ) from exc

        dtype = _mlx_dtype(mx, self.config.dtype)
        log.info("preloading mlx-qwen3-asr model: model=%s dtype=%s", self.config.model, self.config.dtype)
        return Session(model=self.config.model, dtype=dtype)

    def _session_for_current_thread(self):
        current = threading.get_ident()
        if self._session is None:
            log.warning("mlx-qwen3-asr model was not preloaded before transcribe; loading now")
            self.warm_up()
        if self._owner_thread_id == current:
            return self._session

        thread_session = getattr(self._thread_local, "session", None)
        if thread_session is None:
            log.warning(
                "mlx-qwen3-asr transcribe called from a different thread than preload; "
                "creating a thread-local session for this request"
            )
            thread_session = self._create_session()
            self._thread_local.session = thread_session
        return thread_session

    def _transcribe_kwargs(self, context: DictationContext | None) -> dict[str, Any]:
        qwen_context = build_qwen_context(self.config, context)
        language = _qwen_language(self.config.language)
        kwargs: dict[str, Any] = {
            "context": qwen_context,
            "language": language,
            "return_timestamps": self.config.return_timestamps,
            "return_chunks": self.config.return_chunks,
            "verbose": self.config.verbose,
            "num_draft_tokens": self.config.num_draft_tokens,
        }
        if self.config.draft_model:
            kwargs["draft_model"] = self.config.draft_model
        if self.config.max_new_tokens > 0:
            kwargs["max_new_tokens"] = self.config.max_new_tokens
        return kwargs


def _mlx_dtype(mx: Any, dtype: str):
    normalized = dtype.lower().replace("-", "")
    if normalized in {"float16", "fp16"}:
        return mx.float16
    if normalized in {"float32", "fp32"}:
        return mx.float32
    if normalized in {"bfloat16", "bf16"} and hasattr(mx, "bfloat16"):
        return mx.bfloat16
    raise ValueError(f"Unsupported ASR dtype for mlx-qwen3-asr: {dtype}")


def _qwen_language(language: str | None) -> str | None:
    if not language or language == "auto":
        return None
    mapping = {
        "en": "English",
        "eng": "English",
        "english": "English",
        "zh": "Chinese",
        "zho": "Chinese",
        "chinese": "Chinese",
        "ja": "Japanese",
        "japanese": "Japanese",
        "ko": "Korean",
        "korean": "Korean",
    }
    return mapping.get(language.strip().lower(), language)


def _parse_qwen_result(result: Any) -> Transcript:
    text = str(getattr(result, "text", "") or "").strip()
    language = getattr(result, "language", None)
    segments: list[Segment] = []

    raw_segments = getattr(result, "segments", None) or getattr(result, "chunks", None) or []
    for item in raw_segments:
        if isinstance(item, dict):
            segments.append(
                Segment(
                    start=_float_or_none(item.get("start")),
                    end=_float_or_none(item.get("end")),
                    text=str(item.get("text", "")).strip(),
                )
            )

    metadata: dict[str, object] = {}
    for attr in ("chunks", "speaker_segments", "finish_reason", "truncated"):
        value = getattr(result, attr, None)
        if value is not None:
            metadata[attr] = value
    try:
        metadata["raw"] = asdict(result)
    except Exception:
        pass
    return Transcript(
        text=text,
        language=str(language) if language else None,
        segments=segments,
        metadata=metadata,
    )


def _float_or_none(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None
