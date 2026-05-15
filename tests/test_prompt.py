from __future__ import annotations

import unittest

from dictation.context.models import DictationContext
from dictation.correction.prompt import (
    AUTOCORRECT_SYSTEM_PROMPT,
    COMMAND_SYSTEM_PROMPT,
    parse_correction_request,
    render_autocorrect_prompt,
    render_command_prompt,
)


class SystemPromptTests(unittest.TestCase):
    def test_autocorrect_system_prompt_describes_source_of_truth(self) -> None:
        self.assertIn("raw ASR transcript as the source of truth", AUTOCORRECT_SYSTEM_PROMPT)
        self.assertIn("Use current context only to disambiguate", AUTOCORRECT_SYSTEM_PROMPT)
        self.assertIn("explicit no-speech marker", AUTOCORRECT_SYSTEM_PROMPT)

    def test_command_system_prompt_generates_shell_commands(self) -> None:
        self.assertIn("ready-to-run shell command", COMMAND_SYSTEM_PROMPT)
        self.assertIn("macOS/BSD-compatible", COMMAND_SYSTEM_PROMPT)
        self.assertNotIn("Routing Rules", COMMAND_SYSTEM_PROMPT)


class PromptParsingTests(unittest.TestCase):
    def test_parse_correction_request_without_prefix_is_autocorrect(self) -> None:
        request = parse_correction_request("hello world")
        self.assertEqual(request.mode, "autocorrect")
        self.assertEqual(request.text, "hello world")

    def test_parse_correction_request_with_command_prefix(self) -> None:
        request = parse_correction_request("Command: checkout the pid on port 8000")
        self.assertEqual(request.mode, "command")
        self.assertEqual(request.text, "checkout the pid on port 8000")

    def test_parse_correction_request_with_command_comma_prefix(self) -> None:
        request = parse_correction_request("Command, show me the process that listen on TCP eighty eighty.")
        self.assertEqual(request.mode, "command")
        self.assertEqual(request.text, "show me the process that listen on TCP eighty eighty.")

    def test_parse_correction_request_with_command_period_prefix(self) -> None:
        request = parse_correction_request("Command. Show me the process on TCP 8080.")
        self.assertEqual(request.mode, "command")
        self.assertEqual(request.text, "Show me the process on TCP 8080.")

    def test_parse_correction_request_with_spoken_punctuation_prefix(self) -> None:
        request = parse_correction_request("command comma find all python files")
        self.assertEqual(request.mode, "command")
        self.assertEqual(request.text, "find all python files")

    def test_parse_correction_request_with_spoken_period_prefix(self) -> None:
        request = parse_correction_request("command period show me the process on TCP 888")
        self.assertEqual(request.mode, "command")
        self.assertEqual(request.text, "show me the process on TCP 888")

    def test_parse_correction_request_does_not_touch_non_prefix_text(self) -> None:
        request = parse_correction_request("command line flags are useful")
        self.assertEqual(request.mode, "autocorrect")
        self.assertEqual(request.text, "command line flags are useful")


class RenderPromptTests(unittest.TestCase):
    def test_autocorrect_prompt_contains_context_and_transcript(self) -> None:
        ctx = DictationContext(focused_app_name="Cursor", window_title="plan.md — dictation")
        prompt = render_autocorrect_prompt("hello comma world", ctx)
        self.assertIn("Cursor", prompt)
        self.assertIn("plan.md", prompt)
        self.assertIn("hello comma world", prompt)
        self.assertIn("Current context:", prompt)
        self.assertIn("Raw ASR transcript:", prompt)

    def test_autocorrect_prompt_without_context(self) -> None:
        prompt = render_autocorrect_prompt("hello world")
        self.assertIn("Focused app: unknown", prompt)
        self.assertIn("Window title: unknown", prompt)
        self.assertIn("hello world", prompt)

    def test_command_prompt_contains_request_without_prefix(self) -> None:
        prompt = render_command_prompt("show me the process listening on TCP 8080")
        self.assertIn("Command request:", prompt)
        self.assertIn("show me the process listening on TCP 8080", prompt)
        self.assertNotIn("Command:", prompt.split("Command request:")[-1])

    def test_prompt_includes_selected_text(self) -> None:
        ctx = DictationContext(selected_text="def hello():")
        prompt = render_autocorrect_prompt("rename this function", ctx)
        self.assertIn("Selected text:", prompt)
        self.assertIn("def hello():", prompt)

    def test_prompt_includes_clipboard_text(self) -> None:
        ctx = DictationContext(clipboard_text="some copied text")
        prompt = render_autocorrect_prompt("paste this", ctx)
        self.assertIn("Clipboard text:", prompt)
        self.assertIn("some copied text", prompt)

    def test_prompt_ends_with_output_marker(self) -> None:
        prompt = render_autocorrect_prompt("hello")
        self.assertTrue(prompt.rstrip().endswith("Output:"))


if __name__ == "__main__":
    unittest.main()
