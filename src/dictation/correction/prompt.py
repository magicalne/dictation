from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from dictation.context.models import DictationContext

CorrectionMode = Literal["autocorrect", "command"]

AUTOCORRECT_SYSTEM_PROMPT = """\
You are a smart dictation assistant for a macOS dictation app.

Autocorrect the raw ASR transcript.
- Treat the raw ASR transcript as the source of truth.
- Use current context only to disambiguate spelling, punctuation, capitalization, formatting, and likely technical terms.
- Do not insert the focused app, window title, selected text, or clipboard text into the output unless it is clearly supported by the raw ASR transcript.
- If the raw ASR transcript is empty or an explicit no-speech marker, return an empty string; otherwise do not erase it solely because it seems unlikely.
- Correct ASR errors while preserving the user's intended meaning.
- Preserve code-like syntax when the focused app or window appears to be an editor or terminal.
- Keep punctuation natural.
- Return ONLY the corrected plain text. No explanations, no Markdown, no quotes, no commentary.
"""

COMMAND_SYSTEM_PROMPT = """\
You are a smart dictation assistant for a macOS dictation app.

Generate a ready-to-run shell command from the user's natural language request.
- Output ONLY the shell command. No explanation, no Markdown backticks, no commentary.
- Prefer macOS/BSD-compatible commands.
- Use the most common, idiomatic one-liner.
- Pipe or chain commands when needed for a complete answer.
- Use current context only if it genuinely helps disambiguate the request.
"""

_COMMAND_WORD_RE = re.compile(r"^\s*command\b", re.IGNORECASE)
_SPOKEN_PUNCTUATION_RE = re.compile(
    r"^\s*(?:colon|comma|semicolon|dash|hyphen|minus|period|dot|full\s+stop)\b",
    re.IGNORECASE,
)
_PREFIX_PUNCTUATION = ".:;,!?-—–"


@dataclass(frozen=True, slots=True)
class CorrectionRequest:
    mode: CorrectionMode
    text: str


def parse_correction_request(raw_text: str) -> CorrectionRequest:
    text = raw_text or ""
    match = _COMMAND_WORD_RE.match(text)
    if not match:
        return CorrectionRequest(mode="autocorrect", text=text)

    remainder = text[match.end() :]
    spoken = _SPOKEN_PUNCTUATION_RE.match(remainder)
    if spoken:
        command_text = remainder[spoken.end() :].lstrip()
        return CorrectionRequest(mode="command", text=command_text)

    stripped = remainder.lstrip()
    if stripped and stripped[0] in _PREFIX_PUNCTUATION:
        command_text = stripped.lstrip(_PREFIX_PUNCTUATION + " \t\r\n")
        return CorrectionRequest(mode="command", text=command_text)

    return CorrectionRequest(mode="autocorrect", text=text)


def render_autocorrect_prompt(raw_transcript: str, context: DictationContext | None = None) -> str:
    context_lines = _context_lines(context)
    return (
        "Current context:\n"
        f"{context_lines}\n\n"
        "Raw ASR transcript:\n"
        f"{raw_transcript}\n\n"
        "Output:"
    )


def render_command_prompt(command_request: str, context: DictationContext | None = None) -> str:
    context_lines = _context_lines(context)
    return (
        "Current context:\n"
        f"{context_lines}\n\n"
        "Command request:\n"
        f"{command_request}\n\n"
        "Output:"
    )


def _context_lines(context: DictationContext | None) -> str:
    if context is None:
        return "- Focused app: unknown\n- Window title: unknown"
    lines = []
    lines.append(f"- Focused app: {context.focused_app_name or 'unknown'}")
    lines.append(f"- Window title: {context.window_title or 'unknown'}")
    if context.selected_text:
        lines.append("- Selected text:")
        lines.append(_indent_block(context.selected_text))
    if context.clipboard_text:
        lines.append("- Clipboard text:")
        lines.append(_indent_block(context.clipboard_text))
    return "\n".join(lines)


def _indent_block(text: str) -> str:
    return "\n".join(f"  {line}" for line in text.splitlines())
