"""Static bearer credential for user-token ADX calls."""

from __future__ import annotations

import time

from azure.core.credentials import AccessToken, TokenCredential


class StaticBearerCredential(TokenCredential):
    """Wraps an already-acquired access token for Azure SDKs (e.g. Kusto)."""

    def __init__(self, token: str, *, expires_in_seconds: int = 3500) -> None:
        self._token = token
        self._expires_on = int(time.time()) + expires_in_seconds

    def get_token(self, *scopes: str, **kwargs: object) -> AccessToken:  # noqa: ARG002
        return AccessToken(self._token, self._expires_on)
