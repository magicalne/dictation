from __future__ import annotations

import unittest

from dictation.config import InsertionConfig
from dictation.insertion.base import InsertionError
import dictation.insertion.clipboard as clipboard_module


class FakePasteboard:
    value = "old"

    @staticmethod
    def get_text() -> str:
        return FakePasteboard.value

    @staticmethod
    def set_text(text: str) -> None:
        FakePasteboard.value = text


class ClipboardInsertionTests(unittest.TestCase):
    def test_failed_shortcut_keeps_dictated_text_on_clipboard(self) -> None:
        old_pasteboard = clipboard_module.pasteboard
        old_send = clipboard_module.send_shortcut
        old_trusted = clipboard_module.is_accessibility_trusted
        try:
            FakePasteboard.value = "old"
            clipboard_module.pasteboard = FakePasteboard
            clipboard_module.is_accessibility_trusted = lambda prompt=False: True

            def fail_send(shortcut: str, *, backend: str) -> None:  # noqa: ARG001
                raise RuntimeError("not allowed")

            clipboard_module.send_shortcut = fail_send
            inserter = clipboard_module.ClipboardPasteInserter(
                InsertionConfig(pre_paste_delay_ms=0, restore_delay_ms=0, keep_clipboard_on_paste_failure=True)
            )
            with self.assertRaises(InsertionError):
                inserter.insert("dictated text")
            self.assertEqual(FakePasteboard.value, "dictated text")
        finally:
            clipboard_module.pasteboard = old_pasteboard
            clipboard_module.send_shortcut = old_send
            clipboard_module.is_accessibility_trusted = old_trusted


if __name__ == "__main__":
    unittest.main()
