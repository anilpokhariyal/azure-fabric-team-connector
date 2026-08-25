"""Tests for user-token device-code / OBO helpers."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.auth.user_token import exchange_assertion, poll_device_login, start_device_login
from src.config.settings import Settings
from src.models.errors import AuthError, ValidationError


def _settings() -> Settings:
    return Settings(
        fabric_workspace_id="11111111-1111-1111-1111-111111111111",
        fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
        azure_tenant_id="tid",
        microsoft_app_id="app",
    )


def test_start_device_login() -> None:
    app = MagicMock()
    app.initiate_device_flow.return_value = {
        "user_code": "ABCD",
        "device_code": "dc",
        "verification_uri": "https://microsoft.com/devicelogin",
        "message": "Go sign in",
        "expires_in": 900,
        "interval": 5,
    }
    with patch("msal.PublicClientApplication", return_value=app):
        out = start_device_login(_settings())
    assert out["status"] == "pending"
    assert out["user_code"] == "ABCD"
    assert out["flow"]["device_code"] == "dc"


def test_poll_device_login_pending_and_ready() -> None:
    app = MagicMock()
    app.acquire_token_by_device_flow.return_value = {"error": "authorization_pending"}
    with patch("msal.PublicClientApplication", return_value=app):
        pending = poll_device_login(_settings(), {"device_code": "dc", "user_code": "x"})
    assert pending["status"] == "pending"

    app.acquire_token_by_device_flow.return_value = {
        "access_token": "tok",
        "expires_in": 3600,
        "scope": "x",
    }
    with patch("msal.PublicClientApplication", return_value=app):
        ready = poll_device_login(_settings(), {"device_code": "dc"})
    assert ready["status"] == "ready"
    assert ready["access_token"] == "tok"


def test_poll_requires_flow() -> None:
    with pytest.raises(ValidationError):
        poll_device_login(_settings(), {})


def test_exchange_assertion() -> None:
    with patch("src.auth.user_token.exchange_for_fabric_token", return_value="fabric"):
        out = exchange_assertion(_settings(), "assertion")
    assert out["access_token"] == "fabric"


def test_start_requires_ids() -> None:
    with pytest.raises(AuthError, match="AZURE_TENANT_ID"):
        start_device_login(
            Settings(
                fabric_workspace_id="11111111-1111-1111-1111-111111111111",
                fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
            )
        )
