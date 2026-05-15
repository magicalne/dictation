from __future__ import annotations

import re
from collections.abc import Iterable

from dictation.config import ASRConfig
from dictation.context.models import DictationContext

_CONTEXT_MODES = {"off", "provider_default", "glossary", "legacy_sentence"}
_TITLE_SPLIT_RE = re.compile(r"\s+(?:[—–-]|\||•|·)\s+|[\n\r\t]+")
_TOKEN_RE = re.compile(r"[\w][\w.+#/@-]{1,}", re.UNICODE)
_LABEL_RE = re.compile(r"\b(?:focused app|window title|selected text|clipboard text)\s*:", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")

_STOP_TERMS = {
    "app",
    "application",
    "browser",
    "clipboard",
    "class",
    "def",
    "dictating",
    "document",
    "focused",
    "google",
    "home",
    "import",
    "return",
    "selected",
    "self",
    "speaker",
    "text",
    "the",
    "title",
    "unknown",
    "untitled",
    "user",
    "using",
    "window",
}


class ASRContextModeError(ValueError):
    pass


def normalize_context_mode(mode: str | None) -> str:
    normalized = (mode or "provider_default").strip().lower().replace("-", "_")
    if normalized not in _CONTEXT_MODES:
        raise ASRContextModeError(
            f"Unsupported ASR context mode: {mode!r}. Expected one of {sorted(_CONTEXT_MODES)}"
        )
    return normalized


def build_whisper_initial_prompt(config: ASRConfig, context: DictationContext | None) -> str | None:
    """Build a Whisper prompt.

    Whisper prompts are decoder context, not instructions. By default we only
    include explicitly configured user bias text. App/window context is included
    only in glossary or legacy modes to avoid prompt text being hallucinated
    when the audio is silent or ambiguous.
    """

    mode = normalize_context_mode(config.asr_context_mode)
    parts: list[str] = []
    _append_if_text(parts, config.initial_prompt)
    _append_if_text(parts, config.manual_bias_terms)

    if mode == "glossary":
        terms = extract_bias_terms(config, context)
        if terms:
            parts.append(", ".join(terms))
    elif mode == "legacy_sentence":
        _append_if_text(parts, _build_legacy_sentence(context))

    return _limit_prompt(" ".join(parts), config.max_context_prompt_chars)


def build_qwen_context(config: ASRConfig, context: DictationContext | None) -> str:
    """Build Qwen3-ASR context.

    Qwen3-ASR officially supports context tokens as background vocabulary.
    Keep the format term-like instead of full app-state prose.
    """

    mode = normalize_context_mode(config.asr_context_mode)
    parts: list[str] = []
    _append_if_text(parts, config.initial_prompt)
    _append_if_text(parts, config.manual_bias_terms)

    if mode in {"provider_default", "glossary"}:
        terms = extract_bias_terms(config, context)
        if terms:
            parts.append(" ".join(terms))
    elif mode == "legacy_sentence":
        _append_if_text(parts, _build_legacy_sentence(context))

    return _limit_prompt(" ".join(parts), config.max_context_prompt_chars) or ""


def extract_bias_terms(config: ASRConfig, context: DictationContext | None) -> list[str]:
    if context is None:
        return []

    candidates: list[str] = []
    _extend_with_phrase(candidates, context.focused_app_name)
    _extend_with_window_title(candidates, context.window_title)

    if config.include_selection_in_asr_context:
        _extend_with_identifier_terms(candidates, context.selected_text)
    if config.include_clipboard_in_asr_context:
        _extend_with_identifier_terms(candidates, context.clipboard_text)

    return _dedupe_terms(candidates, max_terms=config.max_bias_terms)


def _append_if_text(parts: list[str], text: str | None) -> None:
    cleaned = _clean_text(text)
    if cleaned:
        parts.append(cleaned)


def _extend_with_phrase(candidates: list[str], text: str | None) -> None:
    cleaned = _clean_text(text)
    if not cleaned:
        return
    if _looks_useful_term(cleaned):
        candidates.append(cleaned)
    for token in _TOKEN_RE.findall(cleaned):
        if _looks_useful_term(token):
            candidates.append(token)


def _extend_with_window_title(candidates: list[str], text: str | None) -> None:
    cleaned = _clean_text(text)
    if not cleaned:
        return
    for part in _TITLE_SPLIT_RE.split(cleaned):
        _extend_with_phrase(candidates, part)


def _extend_with_identifier_terms(candidates: list[str], text: str | None) -> None:
    cleaned = _clean_text(text)
    if not cleaned:
        return
    for token in _TOKEN_RE.findall(cleaned[:500]):
        if _looks_useful_term(token):
            candidates.append(token)


def _dedupe_terms(candidates: Iterable[str], *, max_terms: int) -> list[str]:
    terms: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        cleaned = _clean_term(candidate)
        if not cleaned or not _looks_useful_term(cleaned):
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        terms.append(cleaned)
        if max_terms > 0 and len(terms) >= max_terms:
            break
    return terms


def _clean_text(text: str | None) -> str:
    if text is None:
        return ""
    cleaned = _LABEL_RE.sub(" ", str(text))
    cleaned = cleaned.replace("\x00", " ")
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def _clean_term(term: str) -> str:
    cleaned = _clean_text(term).strip(" \t\r\n,;:()[]{}<>\"'`“”‘’")
    if len(cleaned) > 60:
        cleaned = cleaned[:60].rstrip(" .,:;-/")
    return cleaned


def _looks_useful_term(term: str) -> bool:
    cleaned = _clean_term(term)
    if len(cleaned) < 2:
        return False
    if cleaned.casefold() in _STOP_TERMS:
        return False
    # Avoid feeding whole sentences to ASR glossary mode.
    if len(cleaned.split()) > 4:
        return False
    return any(ch.isalnum() for ch in cleaned)


def _build_legacy_sentence(context: DictationContext | None) -> str | None:
    if context is None:
        return None
    context_lines: list[str] = []
    if context.focused_app_name:
        context_lines.append(_clean_text(context.focused_app_name))
    if context.window_title:
        context_lines.append(_clean_text(context.window_title))
    if context.selected_text:
        context_lines.append(_clean_text(context.selected_text[:200]))
    if context.clipboard_text:
        context_lines.append(_clean_text(context.clipboard_text[:200]))
    context_lines = [line for line in context_lines if line]
    if not context_lines:
        return None
    joined = ", ".join(context_lines)
    return f"The user is dictating while using {joined}."


def _limit_prompt(prompt: str, max_chars: int) -> str | None:
    cleaned = _clean_text(prompt)
    if not cleaned:
        return None
    if max_chars and len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip()
    return cleaned or None
