from __future__ import annotations

import unittest

from dictation.asr.mlx_whisper import MLXWhisperTranscriber
from dictation.config import ASRConfig
from dictation.context.models import DictationContext


class MLXWhisperConfigTests(unittest.TestCase):
    def test_kwargs_force_english_and_do_not_include_context_prompt_by_default(self) -> None:
        cfg = ASRConfig()
        transcriber = MLXWhisperTranscriber(cfg)
        kwargs = transcriber._transcribe_kwargs(  # noqa: SLF001
            DictationContext(focused_app_name="Cursor", window_title="README.md")
        )
        self.assertEqual(kwargs["language"], "en")
        self.assertEqual(kwargs["temperature"], 0.0)
        self.assertFalse(kwargs["condition_on_previous_text"])
        self.assertNotIn("initial_prompt", kwargs)

    def test_glossary_mode_includes_short_context_terms(self) -> None:
        cfg = ASRConfig(asr_context_mode="glossary")
        transcriber = MLXWhisperTranscriber(cfg)
        kwargs = transcriber._transcribe_kwargs(  # noqa: SLF001
            DictationContext(focused_app_name="Cursor", window_title="README.md")
        )
        self.assertIn("initial_prompt", kwargs)
        self.assertIn("Cursor", kwargs["initial_prompt"])
        self.assertIn("README.md", kwargs["initial_prompt"])
        self.assertNotIn("The user is dictating", kwargs["initial_prompt"])

    def test_no_initial_prompt_without_local_context_by_default(self) -> None:
        cfg = ASRConfig()
        transcriber = MLXWhisperTranscriber(cfg)
        kwargs = transcriber._transcribe_kwargs(None)  # noqa: SLF001
        self.assertNotIn("initial_prompt", kwargs)

    def test_temperature_tuple_config(self) -> None:
        cfg = ASRConfig(temperature="0.0,0.2,0.4")
        transcriber = MLXWhisperTranscriber(cfg)
        kwargs = transcriber._transcribe_kwargs(None)  # noqa: SLF001
        self.assertEqual(kwargs["temperature"], (0.0, 0.2, 0.4))


if __name__ == "__main__":
    unittest.main()
