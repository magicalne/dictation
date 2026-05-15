from __future__ import annotations

import queue
import time
import unittest

from dictation.app import _drain_hotkey_events


class AppHotkeyQueueTests(unittest.TestCase):
    def test_drain_hotkey_events(self) -> None:
        events: queue.Queue[tuple[str, float]] = queue.Queue()
        events.put(("toggle", time.monotonic()))
        events.put(("toggle", time.monotonic()))
        self.assertEqual(_drain_hotkey_events(events), 2)
        self.assertTrue(events.empty())


if __name__ == "__main__":
    unittest.main()
