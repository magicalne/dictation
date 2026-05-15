from __future__ import annotations

import subprocess


class PasteboardError(RuntimeError):
    pass


def get_text() -> str:
    try:
        proc = subprocess.run(["pbpaste"], check=False, capture_output=True)
    except FileNotFoundError as exc:
        raise PasteboardError("pbpaste is not available; this feature requires macOS") from exc
    if proc.returncode != 0:
        raise PasteboardError(proc.stderr.decode("utf-8", errors="replace").strip() or "pbpaste failed")
    return proc.stdout.decode("utf-8", errors="replace")


def set_text(text: str) -> None:
    try:
        proc = subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=False, capture_output=True)
    except FileNotFoundError as exc:
        raise PasteboardError("pbcopy is not available; this feature requires macOS") from exc
    if proc.returncode != 0:
        raise PasteboardError(proc.stderr.decode("utf-8", errors="replace").strip() or "pbcopy failed")
