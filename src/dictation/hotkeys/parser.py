from __future__ import annotations

ALIASES = {
    "leftcmd": "left_command",
    "left_cmd": "left_command",
    "leftcommand": "left_command",
    "lcmd": "left_command",
    "rightcmd": "right_command",
    "right_cmd": "right_command",
    "rightcommand": "right_command",
    "rcmd": "right_command",
    "cmd": "command",
    "command": "command",
    "⌘": "command",
    "control": "ctrl",
    "ctl": "ctrl",
    "option": "alt",
    "opt": "alt",
    "escape": "esc",
    "return": "enter",
}


def normalize_key(token: str) -> str:
    value = token.strip().lower().replace("-", "_").replace(" ", "_")
    if not value:
        raise ValueError("empty hotkey token")
    return ALIASES.get(value, value)


def parse_trigger(trigger: str) -> list[str]:
    keys = [normalize_key(part) for part in trigger.split(",") if part.strip()]
    if not keys:
        raise ValueError("hotkey trigger must not be empty")
    return keys


def parse_shortcut(shortcut: str) -> tuple[set[str], str]:
    parts = [normalize_key(part) for part in shortcut.split("+") if part.strip()]
    if not parts:
        raise ValueError("shortcut must not be empty")
    key = parts[-1]
    modifiers = set(parts[:-1])
    return modifiers, key
