from __future__ import annotations

import importlib.util
import platform
import shutil
from dataclasses import dataclass

from .accessibility import is_accessibility_trusted, is_macos


@dataclass(slots=True)
class Check:
    name: str
    ok: bool | None
    detail: str


def run_permission_checks() -> list[Check]:
    checks: list[Check] = []
    checks.append(Check("platform", is_macos(), f"{platform.system()} {platform.release()}"))
    checks.append(Check("pbcopy", shutil.which("pbcopy") is not None, "required for clipboard paste insertion"))
    checks.append(Check("pbpaste", shutil.which("pbpaste") is not None, "required for clipboard restore/context"))
    checks.append(Check("afplay", shutil.which("afplay") is not None, "required for configured start/stop sound alerts"))
    checks.append(Check("ffmpeg", shutil.which("ffmpeg") is not None, "required by default for audio preprocessing; install with: brew install ffmpeg"))

    trusted = is_accessibility_trusted(prompt=False)
    detail = "grant Accessibility/Input Monitoring if hotkeys or paste fail"
    checks.append(Check("accessibility", trusted, detail))

    checks.append(Check("mlx_whisper", importlib.util.find_spec("mlx_whisper") is not None, "install with: uv sync --extra asr"))
    checks.append(Check("mlx_qwen3_asr", importlib.util.find_spec("mlx_qwen3_asr") is not None, "install with: uv sync --extra qwen3-asr"))
    checks.append(Check("sounddevice", importlib.util.find_spec("sounddevice") is not None, "install with: uv sync --extra audio"))
    checks.append(Check("numpy", importlib.util.find_spec("numpy") is not None, "needed by sounddevice recorder"))
    checks.append(Check("Quartz", importlib.util.find_spec("Quartz") is not None, "install with: uv sync --extra macos"))
    checks.append(Check("AppKit", importlib.util.find_spec("AppKit") is not None, "install with: uv sync --extra macos"))
    checks.append(Check("ApplicationServices", importlib.util.find_spec("ApplicationServices") is not None, "install with: uv sync --extra macos"))
    return checks
