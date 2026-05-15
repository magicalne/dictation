from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dictation.service.pipeline import DictationPipeline
from dictation.service.session import DictationSession


class RouteError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class Router:
    def __init__(self, session: DictationSession, pipeline: DictationPipeline):
        self.session = session
        self.pipeline = pipeline
        self.inserter = pipeline.inserter

    def handle_get(self, path: str) -> tuple[int, dict[str, object]]:
        parsed = urlparse(path)
        if parsed.path == "/health":
            return 200, {"ok": True, "service": "dictation"}
        if parsed.path == "/state":
            return 200, {"ok": True, "state": self.session.status()}
        raise RouteError(404, "not found")

    def handle_post(self, path: str, body: bytes, headers: dict[str, str]) -> tuple[int, dict[str, object]]:
        parsed = urlparse(path)
        query = parse_qs(parsed.query)
        data = _parse_json(body, headers)

        if parsed.path == "/record/start":
            try:
                audio_path = self.session.start_recording()
            except RuntimeError as exc:
                if _is_invalid_session_transition(exc):
                    raise RouteError(409, str(exc)) from exc
                raise
            return 200, {"ok": True, "audio_path": str(audio_path), "state": self.session.status()}

        if parsed.path == "/record/stop":
            insert = _bool_value(data.get("insert"), default=_bool_query(query, "insert", True))
            try:
                result = self.session.stop_recording(insert=insert)
            except RuntimeError as exc:
                if _is_invalid_session_transition(exc):
                    raise RouteError(409, str(exc)) from exc
                raise
            return 200, {"ok": True, "result": result.to_dict(), "state": self.session.status()}

        if parsed.path in {"/correct", "/dictate/text"}:
            text = data.get("text")
            if not isinstance(text, str):
                raise RouteError(400, "JSON body must contain string field 'text'")
            insert = _bool_value(data.get("insert"), default=False)
            result = self.pipeline.process_text(text, insert=insert)
            return 200, {"ok": True, "result": result.to_dict()}

        if parsed.path == "/insert":
            text = data.get("text")
            if not isinstance(text, str):
                raise RouteError(400, "JSON body must contain string field 'text'")
            self.inserter.insert(text)
            return 200, {"ok": True, "inserted": True}

        if parsed.path in {"/transcribe", "/dictate/audio"}:
            insert_default = parsed.path == "/dictate/audio"
            insert = _bool_value(data.get("insert"), default=_bool_query(query, "insert", insert_default))
            audio_path, delete_input_audio = _audio_path_from_request(body, headers, data)
            result = self.pipeline.process_audio(audio_path, insert=insert, delete_input_audio=delete_input_audio)
            return 200, {"ok": True, "result": result.to_dict()}

        raise RouteError(404, "not found")


def _parse_json(body: bytes, headers: dict[str, str]) -> dict[str, object]:
    ctype = headers.get("content-type", "")
    if not body or "application/json" not in ctype:
        return {}
    try:
        value = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise RouteError(400, "invalid JSON body") from exc
    if not isinstance(value, dict):
        raise RouteError(400, "JSON body must be an object")
    return value


def _audio_path_from_request(body: bytes, headers: dict[str, str], data: dict[str, object]) -> tuple[Path, bool]:
    if isinstance(data.get("path"), str):
        path = Path(str(data["path"])).expanduser()
        if not path.exists():
            raise RouteError(400, f"audio path does not exist: {path}")
        return path, False
    ctype = headers.get("content-type", "")
    if body and "application/json" not in ctype:
        suffix = ".wav"
        if "mpeg" in ctype or "mp3" in ctype:
            suffix = ".mp3"
        elif "mp4" in ctype or "m4a" in ctype:
            suffix = ".m4a"
        fd, tmp = tempfile.mkstemp(prefix="dictation-upload-", suffix=suffix)
        with os.fdopen(fd, "wb") as fh:
            fh.write(body)
        return Path(tmp), True
    raise RouteError(400, "provide JSON {'path': '/path/to/audio.wav'} or raw audio bytes")


def _is_invalid_session_transition(exc: RuntimeError) -> bool:
    message = str(exc)
    return message.startswith("cannot start recording while state is") or message.startswith(
        "cannot stop recording while state is"
    )


def _bool_value(value: object, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _bool_query(query: dict[str, list[str]], key: str, default: bool) -> bool:
    values = query.get(key)
    if not values:
        return default
    return _bool_value(values[-1], default=default)
