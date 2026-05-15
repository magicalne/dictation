from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dictation.asr.base import Transcript
from dictation.asr.guards import clean_transcript, hallucination_reason
from dictation.audio.formats import generate_sine_wave_wav
from dictation.audio.silence import wav_audio_stats


class ASRGuardTests(unittest.TestCase):
    def test_prompt_echo_is_dropped_for_legacy_sentence(self) -> None:
        transcript = Transcript(text="The user is dictating while using Cursor.")
        clean_transcript(transcript, prompt_context="The user is dictating while using Cursor.")
        self.assertEqual(transcript.text, "")
        self.assertEqual(transcript.metadata["dropped_hallucination_reason"], "prompt_echo")

    def test_single_glossary_term_is_not_dropped(self) -> None:
        self.assertIsNone(hallucination_reason("Cursor", prompt_context="Cursor README.md Qwen3-ASR"))

    def test_repetition_loop_is_dropped(self) -> None:
        reason = hallucination_reason("thank you thank you thank you thank you thank you")
        self.assertEqual(reason, "repetition_loop")

    def test_impossible_word_rate_is_dropped(self) -> None:
        reason = hallucination_reason("one two three four five six seven", audio_duration_seconds=0.2)
        self.assertEqual(reason, "impossible_word_rate")


class AudioSilenceTests(unittest.TestCase):
    def test_wav_audio_stats_detects_silent_generated_wav(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = generate_sine_wave_wav(Path(tmp) / "silent.wav", amplitude=0.0)
            stats = wav_audio_stats(path)
        self.assertIsNotNone(stats)
        self.assertEqual(stats.rms, 0.0)
        self.assertEqual(stats.peak, 0.0)

    def test_wav_audio_stats_detects_non_silent_generated_wav(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = generate_sine_wave_wav(Path(tmp) / "tone.wav", amplitude=0.2)
            stats = wav_audio_stats(path)
        self.assertIsNotNone(stats)
        self.assertGreater(stats.rms, 0.01)
        self.assertGreater(stats.peak, 0.1)


if __name__ == "__main__":
    unittest.main()
