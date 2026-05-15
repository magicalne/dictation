from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(slots=True)
class DictationContext:
    focused_app_name: str | None = None
    window_title: str | None = None
    selected_text: str | None = None
    clipboard_text: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return asdict(self)
