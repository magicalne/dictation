from __future__ import annotations

import unittest

from dictation.context.models import DictationContext
from dictation.correction.llm_client import _messages_for_correction
from dictation.correction.prompt import AUTOCORRECT_SYSTEM_PROMPT, COMMAND_SYSTEM_PROMPT


class LLMClientRoutingTests(unittest.TestCase):
    def test_autocorrect_messages_use_autocorrect_prompt(self) -> None:
        messages = _messages_for_correction("hello comma world", DictationContext(focused_app_name="Cursor"))
        self.assertEqual(messages[0]["content"], AUTOCORRECT_SYSTEM_PROMPT)
        self.assertIn("Raw ASR transcript:", messages[1]["content"])
        self.assertIn("hello comma world", messages[1]["content"])

    def test_command_messages_use_command_prompt_and_strip_prefix(self) -> None:
        messages = _messages_for_correction(
            "Command, show me the process that listen on TCP eighty eighty.",
            DictationContext(focused_app_name="Terminal"),
        )
        self.assertEqual(messages[0]["content"], COMMAND_SYSTEM_PROMPT)
        self.assertIn("Command request:", messages[1]["content"])
        self.assertIn("show me the process that listen on TCP eighty eighty.", messages[1]["content"])
        self.assertNotIn("Command, show me the process", messages[1]["content"])

    def test_command_period_messages_use_command_prompt_and_strip_prefix(self) -> None:
        messages = _messages_for_correction(
            "Command. Show me the process on TCP 8080.",
            DictationContext(focused_app_name="Terminal"),
        )
        self.assertEqual(messages[0]["content"], COMMAND_SYSTEM_PROMPT)
        self.assertIn("Command request:", messages[1]["content"])
        self.assertIn("Show me the process on TCP 8080.", messages[1]["content"])
        self.assertNotIn("Command. Show me the process", messages[1]["content"])


if __name__ == "__main__":
    unittest.main()
