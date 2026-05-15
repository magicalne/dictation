from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from dictation.asr.base import Transcript
from dictation.asr.guards import clean_transcript
from dictation.asr.mlx_whisper import create_transcriber
from dictation.audio.ffmpeg import FFmpegPreprocessor
from dictation.audio.silence import audio_duration_seconds, is_likely_silent
from dictation.config import Config
from dictation.context.macos import MacOSContextCollector
from dictation.context.models import DictationContext
from dictation.correction.base import CorrectionError
from dictation.correction.llm_client import create_corrector
from dictation.insertion.base import InsertionError
from dictation.insertion.clipboard import ClipboardPasteInserter
from dictation.insertion.keystrokes import KeystrokeInserter
from dictation.logging import get_logger

log = get_logger(__name__)


@dataclass(slots=True)
class DictationResult:
    raw_text: str
    corrected_text: str
    inserted: bool
    context: DictationContext
    audio_path: str | None = None
    language: str | None = None
    segments: list[dict[str, Any]] | None = None
    correction_error: str | None = None
    insertion_error: str | None = None
    processed_audio_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["context"] = self.context.to_dict()
        return data


class DictationPipeline:
    def __init__(
        self,
        config: Config,
        *,
        transcriber: Any | None = None,
        corrector: Any | None = None,
        context_collector: Any | None = None,
        inserter: Any | None = None,
        audio_preprocessor: Any | None = None,
    ):
        self.config = config
        self.transcriber = transcriber if transcriber is not None else create_transcriber(config.asr)
        self.corrector = corrector if corrector is not None else create_corrector(config.correction)
        self.context_collector = context_collector if context_collector is not None else MacOSContextCollector(config.context)
        self.inserter = inserter if inserter is not None else _create_inserter(config)
        self.audio_preprocessor = audio_preprocessor if audio_preprocessor is not None else FFmpegPreprocessor(config.audio)

    def warm_up(self) -> None:
        if not self.config.asr.preload_model:
            log.info("ASR model preload disabled by config")
            return
        warm_up = getattr(self.transcriber, "warm_up", None)
        if callable(warm_up):
            warm_up()
        else:
            log.debug("transcriber has no warm_up method: %s", type(self.transcriber).__name__)

    def process_audio(
        self,
        audio_path: Path | str,
        *,
        insert: bool = False,
        delete_input_audio: bool = False,
        stage_callback: Callable[[str], None] | None = None,
    ) -> DictationResult:
        context = self._collect_context()
        original_audio_path = Path(audio_path).expanduser()
        processed_audio_path = original_audio_path
        try:
            processed_audio_path = self._preprocess_audio(original_audio_path)
            _emit_stage(stage_callback, "transcribing")
            transcript = self._transcribe_with_silence_guard(processed_audio_path, context)
            raw = transcript.text
            if raw.strip():
                _emit_stage(stage_callback, "correcting")
            corrected, correction_error = self._correct(raw, context)
            if insert and corrected:
                _emit_stage(stage_callback, "inserting")
            inserted, insertion_error = self._insert(corrected, insert)
            if self.config.app.log_transcripts:
                log.info("transcript raw=%r corrected=%r", raw, corrected)
            segments = [asdict(segment) for segment in transcript.segments]
            return DictationResult(
                raw_text=raw,
                corrected_text=corrected,
                inserted=inserted,
                context=context,
                audio_path=str(audio_path),
                processed_audio_path=str(processed_audio_path),
                language=transcript.language,
                segments=segments,
                correction_error=correction_error,
                insertion_error=insertion_error,
            )
        finally:
            _cleanup_audio_paths(
                original_audio_path=original_audio_path,
                processed_audio_path=processed_audio_path,
                delete_input_audio=delete_input_audio,
            )

    def process_text(
        self,
        raw_text: str,
        *,
        insert: bool = False,
        stage_callback: Callable[[str], None] | None = None,
    ) -> DictationResult:
        context = self._collect_context()
        if raw_text.strip():
            _emit_stage(stage_callback, "correcting")
        corrected, correction_error = self._correct(raw_text, context)
        if insert and corrected:
            _emit_stage(stage_callback, "inserting")
        inserted, insertion_error = self._insert(corrected, insert)
        if self.config.app.log_transcripts:
            log.info("text raw=%r corrected=%r", raw_text, corrected)
        return DictationResult(
            raw_text=raw_text,
            corrected_text=corrected,
            inserted=inserted,
            context=context,
            correction_error=correction_error,
            insertion_error=insertion_error,
        )

    def _collect_context(self) -> DictationContext:
        try:
            return self.context_collector.collect()
        except Exception:
            log.exception("context collection failed; continuing without context")
            return DictationContext()

    def _preprocess_audio(self, audio_path: Path) -> Path:
        return self.audio_preprocessor.preprocess(audio_path)

    def _transcribe_with_silence_guard(self, audio_path: Path, context: DictationContext) -> Transcript:
        if is_likely_silent(audio_path, self.config.audio):
            log.info("audio appears silent; skipping ASR: %s", audio_path)
            return Transcript(text="", metadata={"no_speech_gate": True})
        transcript = self._transcribe(audio_path, context)
        duration = audio_duration_seconds(audio_path)
        return clean_transcript(transcript, audio_duration_seconds=duration)

    def _transcribe(self, audio_path: Path, context: DictationContext):
        try:
            return self.transcriber.transcribe(audio_path, context=context)
        except TypeError as exc:
            # Keep tests and third-party transcribers with the original one-argument API working.
            if "context" not in str(exc):
                raise
            return self.transcriber.transcribe(audio_path)

    def _correct(self, raw_text: str, context: DictationContext) -> tuple[str, str | None]:
        if not raw_text.strip():
            log.info("correction skipped: raw transcript is empty")
            return "", None
        try:
            return self.corrector.correct(raw_text, context), None
        except CorrectionError as exc:
            if self.config.error_handling.insert_raw_on_correction_failure:
                log.warning("correction failed; using raw transcript: %s", exc)
                return raw_text, str(exc)
            raise

    def _insert(self, text: str, requested: bool) -> tuple[bool, str | None]:
        if not requested:
            log.info("text insertion skipped: insert=false")
            return False, None
        if not text:
            log.info("text insertion skipped: empty text")
            return False, None
        log.info("text insertion requested: chars=%s", len(text))
        try:
            self.inserter.insert(text)
        except InsertionError as exc:
            log.error("text insertion failed: %s", exc)
            if self.config.error_handling.ignore_insertion_failure:
                return False, str(exc)
            raise
        log.info("text insertion completed")
        return True, None


def _create_inserter(config: Config):
    if config.insertion.method == "clipboard_paste":
        return ClipboardPasteInserter(config.insertion)
    if config.insertion.method == "keystrokes":
        return KeystrokeInserter(config.insertion)
    raise ValueError(f"Unsupported insertion method: {config.insertion.method}")


def _emit_stage(stage_callback: Callable[[str], None] | None, stage: str) -> None:
    if stage_callback is None:
        return
    try:
        stage_callback(stage)
    except Exception:
        log.exception("stage callback failed: %s", stage)


def _cleanup_audio_paths(*, original_audio_path: Path, processed_audio_path: Path, delete_input_audio: bool) -> None:
    cleanup_targets: dict[Path, str] = {}
    if processed_audio_path != original_audio_path:
        cleanup_targets[processed_audio_path] = "processed audio"
    if delete_input_audio:
        cleanup_targets[original_audio_path] = "input audio"
    for path, label in cleanup_targets.items():
        try:
            path.unlink(missing_ok=True)
        except Exception as exc:
            log.warning("could not delete %s temp file %s: %s", label, path, exc)
