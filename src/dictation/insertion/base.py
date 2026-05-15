from __future__ import annotations

from typing import Protocol


class InsertionError(RuntimeError):
    pass


class Inserter(Protocol):
    def insert(self, text: str) -> None:
        ...
