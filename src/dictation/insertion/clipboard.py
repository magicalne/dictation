from __future__ import annotations

import time
from dataclasses import dataclass

from dictation.config import InsertionConfig
from dictation.logging import get_logger
from dictation.macos import pasteboard
from dictation.macos.accessibility import is_accessibility_trusted, send_shortcut

from .base import InsertionError

log = get_logger(__name__)


@dataclass(slots=True)
class ClipboardPasteInserter:
    config: InsertionConfig

    def insert(self, text: str) -> None:
        if not text:
            log.info("clipboard paste skipped: empty text")
            return

        trusted = is_accessibility_trusted(prompt=False)
        if trusted is False:
            log.warning(
                "macOS Accessibility is not trusted; Cmd+V will likely be blocked. "
                "Grant Accessibility permission to the terminal/app running dictation."
            )
            if self.config.prompt_for_accessibility:
                prompted = is_accessibility_trusted(prompt=True)
                log.warning("requested macOS Accessibility prompt; trusted_after_prompt=%s", prompted)

        old_clipboard: str | None = None
        if self.config.restore_clipboard:
            try:
                old_clipboard = pasteboard.get_text()
                log.debug("saved clipboard for restore: chars=%s", len(old_clipboard))
            except Exception as exc:
                log.warning("could not save clipboard before paste; continuing without restore: %s", exc)
                old_clipboard = None

        did_set_clipboard = False
        paste_succeeded = False
        try:
            log.info(
                "clipboard paste begin: chars=%s backend=%s restore=%s pre_delay_ms=%s restore_delay_ms=%s",
                len(text),
                self.config.paste_backend,
                self.config.restore_clipboard,
                self.config.pre_paste_delay_ms,
                self.config.restore_delay_ms,
            )
            pasteboard.set_text(text)
            did_set_clipboard = True
            if self.config.verify_clipboard:
                current = pasteboard.get_text()
                if current != text:
                    raise InsertionError("clipboard verification failed after pbcopy")
            time.sleep(max(0, self.config.pre_paste_delay_ms) / 1000.0)
            send_shortcut(self.config.paste_shortcut, backend=self.config.paste_backend)
            paste_succeeded = True
            log.info("paste shortcut sent: shortcut=%s backend=%s", self.config.paste_shortcut, self.config.paste_backend)
        except Exception as exc:
            if did_set_clipboard and self.config.keep_clipboard_on_paste_failure:
                log.error(
                    "paste shortcut failed after clipboard was set; leaving dictated text on clipboard for manual Cmd+V"
                )
            elif self.config.restore_clipboard and old_clipboard is not None:
                try:
                    pasteboard.set_text(old_clipboard)
                    log.info("clipboard restored after paste failure")
                except Exception as restore_exc:
                    log.warning("could not restore clipboard after paste failure: %s", restore_exc)
            if isinstance(exc, InsertionError):
                raise
            raise InsertionError(f"clipboard paste insertion failed: {exc}") from exc
        finally:
            if paste_succeeded and self.config.restore_clipboard and old_clipboard is not None:
                time.sleep(max(0, self.config.restore_delay_ms) / 1000.0)
                try:
                    pasteboard.set_text(old_clipboard)
                    log.info("clipboard restored after paste delay")
                except Exception as exc:
                    log.warning("paste succeeded but clipboard restore failed: %s", exc)
