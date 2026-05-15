from __future__ import annotations

import unittest

from dictation.hotkeys.parser import parse_shortcut, parse_trigger
from dictation.hotkeys.state_machine import HotkeyStateMachine


class HotkeyParserTests(unittest.TestCase):
    def test_parse_trigger_aliases(self) -> None:
        self.assertEqual(parse_trigger("left_cmd, left command"), ["left_command", "left_command"])

    def test_parse_shortcut(self) -> None:
        mods, key = parse_shortcut("cmd+v")
        self.assertEqual(mods, {"command"})
        self.assertEqual(key, "v")

    def test_double_tap_matches_within_interval(self) -> None:
        sm = HotkeyStateMachine("left_command,left_command", max_interval_ms=350)
        self.assertFalse(sm.feed_key("left_command", timestamp=1.0))
        self.assertTrue(sm.feed_key("left_command", timestamp=1.2))

    def test_double_tap_expires(self) -> None:
        sm = HotkeyStateMachine("left_command,left_command", max_interval_ms=350)
        self.assertFalse(sm.feed_key("left_command", timestamp=1.0))
        self.assertFalse(sm.feed_key("left_command", timestamp=1.5))
        self.assertTrue(sm.feed_key("left_command", timestamp=1.6))


if __name__ == "__main__":
    unittest.main()
