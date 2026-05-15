from __future__ import annotations

import re
from collections import Counter

from .base import Transcript

_WORD_RE = re.compile(r"[\w']+", re.UNICODE)
_CONTEXT_SENTENCE_RE = re.compile(r"\bthe user is dictating while using\b", re.IGNORECASE)
_SPACE_RE = re.compile(r"\s+")


def clean_transcript(
    transcript: Transcript,
    *,
    prompt_context: str | None = None,
    audio_duration_seconds: float | None = None,
) -> Transcript:
    """Drop conservative ASR hallucination patterns.

    These guards intentionally prefer false negatives over false positives: they
    only clear text when it is very likely to be prompt echo, a repetition loop,
    or an impossible amount of words for the audio duration.
    """

    reason = hallucination_reason(
        transcript.text,
        prompt_context=prompt_context,
        audio_duration_seconds=audio_duration_seconds,
    )
    if reason is None:
        return transcript
    transcript.metadata = {**transcript.metadata, "dropped_hallucination_reason": reason}
    transcript.text = ""
    for segment in transcript.segments:
        segment.text = ""
    return transcript


def hallucination_reason(
    text: str,
    *,
    prompt_context: str | None = None,
    audio_duration_seconds: float | None = None,
) -> str | None:
    stripped = (text or "").strip()
    if not stripped:
        return None
    if is_prompt_echo(stripped, prompt_context):
        return "prompt_echo"
    if is_repetition_loop(stripped):
        return "repetition_loop"
    if is_impossible_word_rate(stripped, audio_duration_seconds):
        return "impossible_word_rate"
    return None


def is_prompt_echo(text: str, prompt_context: str | None) -> bool:
    normalized_text = _normalize_for_compare(text)
    if not normalized_text:
        return False
    if _CONTEXT_SENTENCE_RE.search(text):
        return True
    if not prompt_context:
        return False
    normalized_prompt = _normalize_for_compare(prompt_context)
    if not normalized_prompt:
        return False
    text_words = normalized_text.split()
    if len(text_words) < 4:
        # A single real word can legitimately be a glossary term, e.g. "Cursor".
        return False
    if normalized_text == normalized_prompt:
        return True
    return normalized_text in normalized_prompt and len(normalized_text) >= 24


def is_repetition_loop(text: str) -> bool:
    words = _words(text)
    if len(words) < 8:
        return False
    counts = Counter(words)
    most_common_count = counts.most_common(1)[0][1]
    if most_common_count >= 6 and most_common_count / len(words) >= 0.45:
        return True

    # Detect repeated n-grams such as "thank you thank you thank you".
    for n in (2, 3, 4):
        if len(words) < n * 3:
            continue
        grams = [tuple(words[i : i + n]) for i in range(0, len(words) - n + 1, n)]
        if not grams:
            continue
        gram_counts = Counter(grams)
        if gram_counts.most_common(1)[0][1] >= 3:
            return True
    return False


def is_impossible_word_rate(text: str, audio_duration_seconds: float | None) -> bool:
    if audio_duration_seconds is None or audio_duration_seconds <= 0:
        return False
    words = _words(text)
    if len(words) < 5:
        return False
    return len(words) / audio_duration_seconds > 12.0


def _words(text: str) -> list[str]:
    return [word.casefold() for word in _WORD_RE.findall(text)]


def _normalize_for_compare(text: str) -> str:
    words = _words(text)
    return _SPACE_RE.sub(" ", " ".join(words)).strip()
