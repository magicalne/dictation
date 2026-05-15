from __future__ import annotations

import os
from dataclasses import dataclass

from dictation.config import ServerConfig


@dataclass(slots=True)
class Authenticator:
    config: ServerConfig

    @property
    def token(self) -> str | None:
        return os.environ.get(self.config.auth_token_env)

    @property
    def requires_auth(self) -> bool:
        return bool(self.token)

    def verify(self, headers: dict[str, str]) -> bool:
        if not self.requires_auth:
            return True
        token = self.token
        if not token:
            return False
        auth = headers.get("authorization", "")
        if auth.startswith("Bearer ") and auth[7:] == token:
            return True
        return headers.get("x-dictation-token") == token
