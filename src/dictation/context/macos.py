from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass

from dictation.config import ContextConfig
from dictation.macos import pasteboard
from dictation.macos.accessibility import send_cmd_c

from .models import DictationContext


@dataclass(slots=True)
class MacOSContextCollector:
    config: ContextConfig

    def collect(self) -> DictationContext:
        if not self.config.enabled:
            return DictationContext()
        ctx = DictationContext()
        if self.config.include_focused_app:
            ctx.focused_app_name = _frontmost_app_name()
        if self.config.include_window_title:
            ctx.window_title = _frontmost_window_title()
        if self.config.include_clipboard:
            try:
                ctx.clipboard_text = pasteboard.get_text()
            except Exception:
                ctx.clipboard_text = None
        if self.config.include_selected_text:
            ctx.selected_text = _copy_selected_text_preserving_clipboard()
        return ctx


def _frontmost_app_name() -> str | None:
    try:
        from AppKit import NSWorkspace  # type: ignore

        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is not None:
            return str(app.localizedName())
    except Exception:
        pass

    script = 'tell application "System Events" to get name of first application process whose frontmost is true'
    return _osascript(script)


def _frontmost_window_title() -> str | None:
    script = (
        'tell application "System Events" to tell (first application process whose frontmost is true) '
        'to if exists front window then get name of front window else return ""'
    )
    title = _osascript(script)
    return title or None


def _copy_selected_text_preserving_clipboard() -> str | None:
    try:
        old = pasteboard.get_text()
    except Exception:
        old = None
    try:
        send_cmd_c()
        time.sleep(0.08)
        selected = pasteboard.get_text()
        if selected == old:
            return None
        return selected or None
    except Exception:
        return None
    finally:
        if old is not None:
            try:
                pasteboard.set_text(old)
            except Exception:
                pass


def _osascript(script: str) -> str | None:
    try:
        proc = subprocess.run(
            ["osascript", "-e", script],
            check=False,
            capture_output=True,
            text=True,
            timeout=1.5,
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None
