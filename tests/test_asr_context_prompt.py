from __future__ import annotations

import unittest

from dictation.asr.context_prompt import build_qwen_context, build_whisper_initial_prompt, extract_bias_terms
from dictation.config import ASRConfig
from dictation.context.models import DictationContext


class ASRContextPromptTests(unittest.TestCase):
    def test_whisper_provider_default_does_not_include_app_context(self) -> None:
        cfg = ASRConfig(provider="mlx-whisper")
        ctx = DictationContext(focused_app_name="Cursor", window_title="README.md — dictation")
        self.assertIsNone(build_whisper_initial_prompt(cfg, ctx))

    def test_whisper_provider_default_keeps_manual_bias_terms(self) -> None:
        cfg = ASRConfig(provider="mlx-whisper", manual_bias_terms="mlx-whisper Qwen3-ASR")
        ctx = DictationContext(focused_app_name="Cursor", window_title="README.md")
        prompt = build_whisper_initial_prompt(cfg, ctx)
        self.assertEqual(prompt, "mlx-whisper Qwen3-ASR")

    def test_whisper_glossary_mode_uses_short_terms(self) -> None:
        cfg = ASRConfig(provider="mlx-whisper", asr_context_mode="glossary")
        ctx = DictationContext(focused_app_name="Cursor", window_title="README.md — dictation")
        prompt = build_whisper_initial_prompt(cfg, ctx)
        self.assertIsNotNone(prompt)
        self.assertIn("Cursor", prompt or "")
        self.assertIn("README.md", prompt or "")
        self.assertNotIn("The user is dictating", prompt or "")
        self.assertNotIn("Focused app:", prompt or "")

    def test_legacy_sentence_mode_is_explicit(self) -> None:
        cfg = ASRConfig(asr_context_mode="legacy_sentence")
        ctx = DictationContext(focused_app_name="Cursor", window_title="README.md")
        prompt = build_whisper_initial_prompt(cfg, ctx)
        self.assertIn("The user is dictating while using Cursor", prompt or "")

    def test_qwen_provider_default_uses_glossary_context(self) -> None:
        cfg = ASRConfig(provider="mlx-qwen3-asr")
        ctx = DictationContext(focused_app_name="Cursor", window_title="README.md — dictation")
        context = build_qwen_context(cfg, ctx)
        self.assertIn("Cursor", context)
        self.assertIn("README.md", context)
        self.assertNotIn("The user is dictating", context)
        self.assertNotIn("Focused app:", context)

    def test_selected_text_and_clipboard_are_excluded_by_default(self) -> None:
        cfg = ASRConfig(asr_context_mode="glossary")
        ctx = DictationContext(selected_text="def secret_function():", clipboard_text="copiedSecret")
        self.assertEqual(extract_bias_terms(cfg, ctx), [])

    def test_selected_text_can_be_used_as_identifier_terms(self) -> None:
        cfg = ASRConfig(asr_context_mode="glossary", include_selection_in_asr_context=True)
        ctx = DictationContext(selected_text="def _build_initial_prompt(config):")
        terms = extract_bias_terms(cfg, ctx)
        self.assertIn("_build_initial_prompt", terms)
        self.assertIn("config", terms)

    def test_terms_are_deduplicated_and_limited(self) -> None:
        cfg = ASRConfig(asr_context_mode="glossary", max_bias_terms=2)
        ctx = DictationContext(focused_app_name="Cursor", window_title="Cursor — README.md — README.md")
        terms = extract_bias_terms(cfg, ctx)
        self.assertEqual(terms, ["Cursor", "README.md"])


if __name__ == "__main__":
    unittest.main()
