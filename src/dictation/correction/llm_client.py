from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from dictation.config import CorrectionConfig
from dictation.context.models import DictationContext

from .base import CorrectionError
from .noop import NoopCorrector
from .prompt import (
    AUTOCORRECT_SYSTEM_PROMPT,
    COMMAND_SYSTEM_PROMPT,
    CorrectionRequest,
    parse_correction_request,
    render_autocorrect_prompt,
    render_command_prompt,
)


@dataclass(slots=True)
class OpenAICompatibleCorrector:
    config: CorrectionConfig

    def correct(self, raw_text: str, context: DictationContext | None = None) -> str:
        if not raw_text.strip():
            return raw_text
        request = parse_correction_request(raw_text)
        if request.mode == "command" and not request.text.strip():
            return ""
        api_key = os.environ.get(self.config.api_key_env)
        if not api_key:
            raise CorrectionError(
                f"Correction is enabled but ${self.config.api_key_env} is not set"
            )

        payload = {
            "model": self.config.model,
            "temperature": 0,
            "messages": _messages_for_request(request, context),
        }
        url = self.config.base_url.rstrip("/") + "/chat/completions"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
                body = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise CorrectionError(f"LLM correction HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise CorrectionError(f"LLM correction failed: {exc.reason}") from exc
        except TimeoutError as exc:
            raise CorrectionError("LLM correction timed out") from exc

        try:
            data = json.loads(body)
            content = data["choices"][0]["message"]["content"]
        except Exception as exc:
            raise CorrectionError(f"Could not parse LLM response: {body[:500]}") from exc
        return _clean_text(str(content))


def _messages_for_correction(raw_text: str, context: DictationContext | None = None) -> list[dict[str, str]]:
    return _messages_for_request(parse_correction_request(raw_text), context)


def _messages_for_request(request: CorrectionRequest, context: DictationContext | None = None) -> list[dict[str, str]]:
    if request.mode == "command":
        return [
            {"role": "system", "content": COMMAND_SYSTEM_PROMPT},
            {"role": "user", "content": render_command_prompt(request.text, context)},
        ]
    return [
        {"role": "system", "content": AUTOCORRECT_SYSTEM_PROMPT},
        {"role": "user", "content": render_autocorrect_prompt(request.text, context)},
    ]


def create_corrector(config: CorrectionConfig):
    if not config.enabled or config.provider in {"noop", "none"}:
        return NoopCorrector()
    if config.provider == "openai-compatible":
        return OpenAICompatibleCorrector(config)
    raise ValueError(f"Unsupported correction provider: {config.provider}")


def _clean_text(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```") and cleaned.endswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            cleaned = "\n".join(lines[1:-1]).strip()
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (
        cleaned.startswith("'") and cleaned.endswith("'")
    ):
        cleaned = cleaned[1:-1]
    return cleaned
