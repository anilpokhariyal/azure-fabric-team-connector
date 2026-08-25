"""Unit tests for user-token Fabric helpers."""

from __future__ import annotations

import base64
import json
import time
from unittest.mock import MagicMock, patch

import pytest

from src.auth.obo import exchange_for_fabric_token, token_looks_like_fabric
from src.auth.static_bearer import StaticBearerCredential
from src.config.settings import Settings
from src.models.errors import AuthError


def _jwt(payload: dict) -> str:
    header = base64.urlsafe_b64encode(b'{"alg":"none"}').decode().rstrip("=")
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    return f"{header}.{body}.sig"


def test_token_looks_like_fabric() -> None:
    fabric_api = _jwt({"aud": "https://api.fabric.microsoft.com", "scp": "Item.Read.All"})
    kusto = _jwt(
        {
            "aud": "https://trd-vn2fy8nz6cwhz9enh3.z9.kusto.fabric.microsoft.com",
            "scp": "user_impersonation",
        }
    )
    pbi = _jwt({"aud": "https://analysis.windows.net/powerbi/api", "scp": "Item.Read.All"})
    bot = _jwt({"aud": "api://botid-123", "scp": "access_as_user"})
    assert token_looks_like_fabric(fabric_api) is False
    assert token_looks_like_fabric(kusto) is True
    assert token_looks_like_fabric(pbi) is False
    assert token_looks_like_fabric(bot) is False
    assert token_looks_like_fabric("not-a-jwt") is False


def test_describe_token() -> None:
    from src.auth.obo import describe_token

    tok = _jwt({"aud": "https://api.fabric.microsoft.com", "scp": "x", "oid": "o1", "upn": "u@t.com"})
    s = describe_token(tok)
    assert "api.fabric.microsoft.com" in s
    assert "u@t.com" in s
    assert describe_token("not-a-jwt") == "not-jwt"


def test_static_bearer_credential() -> None:
    cred = StaticBearerCredential("abc123", expires_in_seconds=60)
    tok = cred.get_token("https://example/.default")
    assert tok.token == "abc123"
    assert tok.expires_on >= int(time.time())


def test_exchange_for_fabric_token_success() -> None:
    settings = Settings(
        fabric_workspace_id="11111111-1111-1111-1111-111111111111",
        fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
        azure_tenant_id="tid",
        microsoft_app_id="cid",
        microsoft_app_password="sec",
    )
    app = MagicMock()
    app.acquire_token_on_behalf_of.return_value = {"access_token": "fabric-tok"}
    with patch("msal.ConfidentialClientApplication", return_value=app):
        assert exchange_for_fabric_token("assertion", settings) == "fabric-tok"


def test_exchange_for_fabric_token_errors() -> None:
    settings = Settings(
        fabric_workspace_id="11111111-1111-1111-1111-111111111111",
        fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
    )
    with pytest.raises(AuthError, match="OBO requires"):
        exchange_for_fabric_token("x", settings)

    settings = Settings(
        fabric_workspace_id="11111111-1111-1111-1111-111111111111",
        fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
        azure_tenant_id="tid",
        microsoft_app_id="cid",
        microsoft_app_password="sec",
    )
    app = MagicMock()
    app.acquire_token_on_behalf_of.return_value = {"error": "invalid_grant"}
    with patch("msal.ConfidentialClientApplication", return_value=app), pytest.raises(AuthError, match="Failed"):
        exchange_for_fabric_token("assertion", settings)
