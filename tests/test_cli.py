from __future__ import annotations

import unittest

from dictation.asr.mlx_whisper import MockTranscriber
from dictation.audio.noop import NoopAudioPreprocessor
from dictation.cli import build_transcribe_pipeline
from dictation.config import Config
from dictation.context.noop import NoopContextCollector
from dictation.correction.noop import NoopCorrector


class CLITests(unittest.TestCase):
    def test_build_transcribe_pipeline_uses_offline_components_for_mock(self) -> None:
        pipeline = build_transcribe_pipeline(Config(), use_mock=True)
        self.assertIsInstance(pipeline.transcriber, MockTranscriber)
        self.assertIsInstance(pipeline.corrector, NoopCorrector)
        self.assertIsInstance(pipeline.context_collector, NoopContextCollector)
        self.assertIsInstance(pipeline.audio_preprocessor, NoopAudioPreprocessor)


if __name__ == "__main__":
    unittest.main()
