from __future__ import annotations

import unittest
from pathlib import Path

from dictation.config import Config, to_toml


class ExampleConfigTests(unittest.TestCase):
    def test_example_config_matches_default_config_rendering(self) -> None:
        example = (Path(__file__).resolve().parent.parent / "examples" / "config.example.toml").read_text(
            encoding="utf-8"
        )
        self.assertEqual(example, to_toml(Config()))


if __name__ == "__main__":
    unittest.main()
