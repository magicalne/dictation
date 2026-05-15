from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from dictation.config import ServerConfig
from dictation.server.auth import Authenticator


class AuthenticatorTests(unittest.TestCase):
    def test_no_token_means_no_auth_even_on_lan(self) -> None:
        auth = Authenticator(ServerConfig(host="0.0.0.0", allow_lan=True))
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(auth.requires_auth)
            self.assertTrue(auth.verify({}))

    def test_token_requires_matching_header(self) -> None:
        auth = Authenticator(ServerConfig())
        with patch.dict(os.environ, {"DICTATION_SERVER_TOKEN": "secret"}, clear=True):
            self.assertTrue(auth.requires_auth)
            self.assertTrue(auth.verify({"authorization": "Bearer secret"}))
            self.assertTrue(auth.verify({"x-dictation-token": "secret"}))
            self.assertFalse(auth.verify({}))


if __name__ == "__main__":
    unittest.main()
