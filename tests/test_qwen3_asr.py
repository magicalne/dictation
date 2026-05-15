from __future__ import annotations

import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from dictation.asr.mlx_whisper import create_transcriber
from dictation.asr.qwen3_asr import Qwen3ASRTranscriber, _qwen_language
from dictation.config import ASRConfig, Config, write_default_config
from dictation.context.models import DictationContext


@dataclass(frozen=True)
class FakeQwenResult:
    text: str
    language: str
    chunks: list[dict]
    finish_reason: str = "stop"
    truncated: bool = False


class FakeQwenSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def transcribe(self, audio: str, **kwargs):
        self.calls.append((audio, kwargs))
        return FakeQwenResult(
            text="hello from qwen",
            language=kwargs.get("language") or "English",
            chunks=[{"start": 0, "end": 1.2, "text": "hello from qwen"}],
        )


class Qwen3ASRTests(unittest.TestCase):
    def test_provider_factory_aliases(self) -> None:
        cfg = ASRConfig(provider="qwen3", model="Qwen/Qwen3-ASR-0.6B")
        self.assertIsInstance(create_transcriber(cfg), Qwen3ASRTranscriber)

    def test_language_mapping(self) -> None:
        self.assertEqual(_qwen_language("en"), "English")
        self.assertIsNone(_qwen_language("auto"))
        self.assertEqual(_qwen_language("Spanish"), "Spanish")

    def test_transcribe_uses_session_api_and_context(self) -> None:
        cfg = ASRConfig(provider="mlx-qwen3-asr", model="Qwen/Qwen3-ASR-0.6B", language="en", return_chunks=True)
        transcriber = Qwen3ASRTranscriber(cfg)
        session = FakeQwenSession()
        transcriber._session = session  # noqa: SLF001
        import threading

        transcriber._owner_thread_id = threading.get_ident()  # noqa: SLF001
        with tempfile.NamedTemporaryFile(suffix=".wav") as fh:
            result = transcriber.transcribe(Path(fh.name), DictationContext(focused_app_name="Cursor"))
        self.assertEqual(result.text, "hello from qwen")
        self.assertEqual(result.language, "English")
        self.assertEqual(result.segments[0].text, "hello from qwen")
        self.assertEqual(session.calls[0][1]["language"], "English")
        self.assertIn("Cursor", session.calls[0][1]["context"])
        self.assertNotIn("The user is dictating", session.calls[0][1]["context"])
        self.assertNotIn("Focused app:", session.calls[0][1]["context"])


if __name__ == "__main__":
    unittest.main()
