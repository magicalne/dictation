from __future__ import annotations

import logging
import sys
from typing import Optional


def configure_logging(level: str = "info") -> None:
    """Configure process-wide logging with a concise stderr formatter."""

    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        stream=sys.stderr,
        force=True,
    )


def get_logger(name: Optional[str] = None) -> logging.Logger:
    return logging.getLogger(name or "dictation")
