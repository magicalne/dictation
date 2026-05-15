from __future__ import annotations

import platform
import subprocess
import time

from dictation.hotkeys.parser import parse_shortcut


_APPLESCRIPT_MODIFIERS = {
    "command": "command down",
    "ctrl": "control down",
    "alt": "option down",
    "shift": "shift down",
}

_APPLESCRIPT_SPECIAL_KEYS = {
    "enter": 36,
    "tab": 48,
    "space": 49,
    "delete": 51,
    "esc": 53,
    "left": 123,
    "right": 124,
    "down": 125,
    "up": 126,
}

_QUARTZ_KEYCODES = {
    **{chr(ord("a") + idx): code for idx, code in enumerate([0, 11, 8, 2, 14, 3, 5, 4, 34, 38, 40, 37, 46, 45, 31, 35, 12, 15, 1, 17, 32, 9, 13, 7, 16, 6])},
    "0": 29,
    "1": 18,
    "2": 19,
    "3": 20,
    "4": 21,
    "5": 23,
    "6": 22,
    "7": 26,
    "8": 28,
    "9": 25,
    "enter": 36,
    "tab": 48,
    "space": 49,
    "delete": 51,
    "esc": 53,
    "left": 123,
    "right": 124,
    "down": 125,
    "up": 126,
}

_MODIFIER_ORDER = ("command", "shift", "alt", "ctrl")


def is_macos() -> bool:
    return platform.system() == "Darwin"


def is_accessibility_trusted(prompt: bool = False) -> bool | None:
    """Return Accessibility trust status when macOS exposes the API.

    Returns None when the check cannot be performed on the current platform or
    PyObjC/ApplicationServices is not installed.
    """

    if not is_macos():
        return None
    api = _accessibility_api()
    if api is None:
        return None
    if prompt and hasattr(api, "AXIsProcessTrustedWithOptions"):
        try:
            return bool(api.AXIsProcessTrustedWithOptions({api.kAXTrustedCheckOptionPrompt: True}))
        except Exception:
            pass
    if hasattr(api, "AXIsProcessTrusted"):
        try:
            return bool(api.AXIsProcessTrusted())
        except Exception:
            return None
    return None


def _accessibility_api():
    for module_name in ("ApplicationServices", "Quartz"):
        try:
            module = __import__(module_name)
        except Exception:
            continue
        if hasattr(module, "AXIsProcessTrusted") or hasattr(module, "AXIsProcessTrustedWithOptions"):
            return module
    return None


def send_cmd_v(*, backend: str = "applescript") -> None:
    send_shortcut("cmd+v", backend=backend)


def send_cmd_c(*, backend: str = "applescript") -> None:
    send_shortcut("cmd+c", backend=backend)


def send_shortcut(shortcut: str, *, backend: str = "applescript") -> None:
    modifiers, key = parse_shortcut(shortcut)
    if backend == "applescript":
        _send_shortcut_applescript(shortcut, modifiers, key)
        return
    if backend == "quartz":
        _send_shortcut_quartz(shortcut, modifiers, key)
        return
    raise ValueError(f"unsupported paste backend: {backend}")


def _send_shortcut_applescript(shortcut: str, modifiers: set[str], key: str) -> None:
    key_expr = _applescript_key_expression(key)
    modifier_exprs = [_APPLESCRIPT_MODIFIERS[name] for name in _sorted_modifiers(modifiers)]
    script = f'tell application "System Events" to {key_expr}'
    if modifier_exprs:
        script += f" using {{{', '.join(modifier_exprs)}}}"
    proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "osascript failed").strip()
        raise RuntimeError(
            f"AppleScript shortcut {shortcut!r} failed: {detail}. "
            "Grant Accessibility permission to the terminal/app running dictation, "
            "then restart `dictation run`."
        )


def _send_shortcut_quartz(shortcut: str, modifiers: set[str], key: str) -> None:
    try:
        import Quartz  # type: ignore
    except Exception as exc:  # pragma: no cover - optional macOS package
        raise RuntimeError("Quartz/PyObjC is not installed; use insertion.paste_backend='applescript'") from exc

    keycode = _quartz_keycode(key)
    source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    down = Quartz.CGEventCreateKeyboardEvent(source, keycode, True)
    up = Quartz.CGEventCreateKeyboardEvent(source, keycode, False)
    flags = _quartz_modifier_flags(Quartz, modifiers)
    Quartz.CGEventSetFlags(down, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, down)
    time.sleep(0.02)
    Quartz.CGEventSetFlags(up, 0)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, up)


def _applescript_key_expression(key: str) -> str:
    if key in _APPLESCRIPT_SPECIAL_KEYS:
        return f"key code {_APPLESCRIPT_SPECIAL_KEYS[key]}"
    if len(key) == 1:
        escaped = key.replace("\\", "\\\\").replace('"', '\\"')
        return f'keystroke "{escaped}"'
    raise ValueError(f"unsupported AppleScript shortcut key: {key}")


def _quartz_keycode(key: str) -> int:
    if key not in _QUARTZ_KEYCODES:
        raise ValueError(f"unsupported Quartz shortcut key: {key}")
    return _QUARTZ_KEYCODES[key]


def _quartz_modifier_flags(quartz: object, modifiers: set[str]) -> int:
    flags = 0
    mapping = {
        "command": getattr(quartz, "kCGEventFlagMaskCommand"),
        "ctrl": getattr(quartz, "kCGEventFlagMaskControl"),
        "alt": getattr(quartz, "kCGEventFlagMaskAlternate"),
        "shift": getattr(quartz, "kCGEventFlagMaskShift"),
    }
    for name in modifiers:
        try:
            flags |= mapping[name]
        except KeyError as exc:
            raise ValueError(f"unsupported shortcut modifier: {name}") from exc
    return flags


def _sorted_modifiers(modifiers: set[str]) -> list[str]:
    rank = {name: idx for idx, name in enumerate(_MODIFIER_ORDER)}
    return sorted(modifiers, key=lambda name: rank.get(name, len(rank)))
