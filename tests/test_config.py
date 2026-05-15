from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dictation.config import Config, load_config, to_toml, write_default_config


class ConfigTests(unittest.TestCase):
    def test_defaults_match_plan(self) -> None:
        cfg = Config()
        self.assertTrue(cfg.hotkey.enabled)
        self.assertEqual(cfg.hotkey.trigger, "left_command,left_command")
        self.assertEqual(cfg.asr.provider, "mlx-whisper")
        self.assertTrue(cfg.asr.preload_model)
        self.assertEqual(cfg.asr.language, "en")
        self.assertTrue(cfg.audio.preprocess_with_ffmpeg)
        self.assertTrue(cfg.audio.silence_detection)
        self.assertFalse(cfg.asr.condition_on_previous_text)
        self.assertEqual(cfg.asr.asr_context_mode, "provider_default")
        self.assertEqual(cfg.asr.max_context_prompt_chars, 300)
        self.assertTrue(cfg.feedback.enabled)
        self.assertEqual(cfg.feedback.start_sound, "/System/Library/Sounds/Glass.aiff")
        self.assertEqual(cfg.insertion.paste_backend, "applescript")
        self.assertTrue(cfg.insertion.keep_clipboard_on_paste_failure)
        self.assertTrue(cfg.error_handling.ignore_insertion_failure)
        self.assertTrue(cfg.correction.enabled)
        self.assertEqual(cfg.server.port, 47832)

    def test_write_and_load_default_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            write_default_config(path)
            cfg = load_config(path, create=False)
            self.assertEqual(cfg.audio.sample_rate, 16000)
            rendered = to_toml(cfg)
            self.assertIn("[correction]", rendered)
            self.assertIn("preprocess_with_ffmpeg = true", rendered)
            self.assertIn("preload_model = true", rendered)
            self.assertIn('language = "en"', rendered)
            self.assertIn('dtype = "float16"', rendered)
            self.assertIn('asr_context_mode = "provider_default"', rendered)
            self.assertIn("silence_detection = true", rendered)
            self.assertIn("[feedback]", rendered)
            self.assertIn("keep_clipboard_on_paste_failure = true", rendered)
            self.assertIn("ignore_insertion_failure = true", rendered)

    def test_load_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text('[server]\nport = 9999\n[correction]\nenabled = false\n', encoding="utf-8")
            cfg = load_config(path, create=False)
            self.assertEqual(cfg.server.port, 9999)
            self.assertFalse(cfg.correction.enabled)
            self.assertEqual(cfg.hotkey.max_interval_ms, 350)

    def test_legacy_config_migrates_old_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            old_prompt = "The speaker is dictating in English. Transcribe as natural English text. Do not translate to Chinese."
            path.write_text(
                f'[asr]\nlanguage = "auto"\ninitial_prompt = "{old_prompt}"\n[insertion]\nrestore_delay_ms = 250\n',
                encoding="utf-8",
            )
            cfg = load_config(path, create=False)
            self.assertEqual(cfg.asr.language, "en")
            self.assertEqual(cfg.asr.initial_prompt, "")
            self.assertEqual(cfg.insertion.restore_delay_ms, 1200)
            self.assertEqual(cfg.insertion.paste_backend, "applescript")

    def test_validate_normalizes_provider_aliases_and_shortcuts(self) -> None:
        cfg = Config()
        cfg.asr.provider = "qwen3"
        cfg.insertion.paste_shortcut = "command+shift+v"
        cfg.validate()
        self.assertEqual(cfg.asr.provider, "mlx-qwen3-asr")

    def test_invalid_insertion_method_raises(self) -> None:
        cfg = Config()
        cfg.insertion.method = "typing"
        with self.assertRaises(ValueError):
            cfg.validate()


if __name__ == "__main__":
    unittest.main()
