from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dictation.asr.base import Transcript
from dictation.audio.formats import generate_sine_wave_wav
from dictation.config import Config
from dictation.context.models import DictationContext
from dictation.insertion.base import InsertionError
from dictation.service.pipeline import DictationPipeline


class FakeTranscriber:
    def __init__(self) -> None:
        self.warmed = False
        self.calls = 0

    def warm_up(self) -> None:
        self.warmed = True

    def transcribe(self, audio_path: Path, context: DictationContext | None = None) -> Transcript:
        self.calls += 1
        return Transcript(text="hello comma world", language="en", metadata={"context_app": context.focused_app_name if context else None})


class FakeCorrector:
    def correct(self, raw_text: str, context: DictationContext | None = None) -> str:
        return raw_text.replace(" comma", ",")


class FakeContextCollector:
    def collect(self) -> DictationContext:
        return DictationContext(focused_app_name="TextEdit", window_title="Untitled")


class FakeAudioPreprocessor:
    def preprocess(self, audio_path: Path) -> Path:
        return audio_path


class TempAudioPreprocessor:
    def __init__(self) -> None:
        self.outputs: list[Path] = []

    def preprocess(self, audio_path: Path) -> Path:
        output = audio_path.with_name(audio_path.stem + "-processed.wav")
        output.write_bytes(audio_path.read_bytes())
        self.outputs.append(output)
        return output


class FakeInserter:
    def __init__(self) -> None:
        self.inserted: list[str] = []

    def insert(self, text: str) -> None:
        self.inserted.append(text)


class FailingInserter:
    def insert(self, text: str) -> None:  # noqa: ARG002
        raise InsertionError("blocked by macOS permissions")


class PipelineTests(unittest.TestCase):
    def test_warm_up_preloads_transcriber(self) -> None:
        transcriber = FakeTranscriber()
        pipeline = DictationPipeline(
            Config(),
            transcriber=transcriber,
            corrector=FakeCorrector(),
            context_collector=FakeContextCollector(),
            inserter=FakeInserter(),
            audio_preprocessor=FakeAudioPreprocessor(),
        )
        pipeline.warm_up()
        self.assertTrue(transcriber.warmed)

    def test_process_audio_corrects_and_inserts(self) -> None:
        inserter = FakeInserter()
        pipeline = DictationPipeline(
            Config(),
            transcriber=FakeTranscriber(),
            corrector=FakeCorrector(),
            context_collector=FakeContextCollector(),
            inserter=inserter,
            audio_preprocessor=FakeAudioPreprocessor(),
        )
        with tempfile.NamedTemporaryFile(suffix=".wav") as fh:
            result = pipeline.process_audio(Path(fh.name), insert=True)
        self.assertEqual(result.raw_text, "hello comma world")
        self.assertEqual(result.corrected_text, "hello, world")
        self.assertTrue(result.inserted)
        self.assertEqual(inserter.inserted, ["hello, world"])
        self.assertEqual(result.context.focused_app_name, "TextEdit")

    def test_silent_audio_skips_asr_correction_and_insertion(self) -> None:
        transcriber = FakeTranscriber()
        inserter = FakeInserter()
        pipeline = DictationPipeline(
            Config(),
            transcriber=transcriber,
            corrector=FakeCorrector(),
            context_collector=FakeContextCollector(),
            inserter=inserter,
            audio_preprocessor=FakeAudioPreprocessor(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            audio = generate_sine_wave_wav(Path(tmp) / "silent.wav", amplitude=0.0)
            result = pipeline.process_audio(audio, insert=True)
        self.assertEqual(result.raw_text, "")
        self.assertEqual(result.corrected_text, "")
        self.assertFalse(result.inserted)
        self.assertEqual(transcriber.calls, 0)
        self.assertEqual(inserter.inserted, [])

    def test_process_text_without_insert(self) -> None:
        inserter = FakeInserter()
        pipeline = DictationPipeline(
            Config(),
            transcriber=FakeTranscriber(),
            corrector=FakeCorrector(),
            context_collector=FakeContextCollector(),
            inserter=inserter,
            audio_preprocessor=FakeAudioPreprocessor(),
        )
        result = pipeline.process_text("test comma one", insert=False)
        self.assertEqual(result.corrected_text, "test, one")
        self.assertFalse(result.inserted)
        self.assertEqual(inserter.inserted, [])

    def test_process_audio_cleans_up_owned_input_and_processed_temp_files(self) -> None:
        preprocessor = TempAudioPreprocessor()
        pipeline = DictationPipeline(
            Config(),
            transcriber=FakeTranscriber(),
            corrector=FakeCorrector(),
            context_collector=FakeContextCollector(),
            inserter=FakeInserter(),
            audio_preprocessor=preprocessor,
        )
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "input.wav"
            audio.write_bytes(b"RIFFfake")
            result = pipeline.process_audio(audio, delete_input_audio=True)
            processed = Path(result.processed_audio_path or "")
            self.assertFalse(audio.exists())
            self.assertFalse(processed.exists())

    def test_insertion_failure_is_reported_without_crashing_by_default(self) -> None:
        pipeline = DictationPipeline(
            Config(),
            transcriber=FakeTranscriber(),
            corrector=FakeCorrector(),
            context_collector=FakeContextCollector(),
            inserter=FailingInserter(),
            audio_preprocessor=FakeAudioPreprocessor(),
        )
        result = pipeline.process_text("test comma one", insert=True)
        self.assertEqual(result.corrected_text, "test, one")
        self.assertFalse(result.inserted)
        self.assertIn("blocked by macOS", result.insertion_error or "")


if __name__ == "__main__":
    unittest.main()
