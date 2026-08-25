"""Auth / token provider tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import ClientAuthenticationError

from src.auth.token_provider import FabricTokenProvider
from src.config.settings import Settings
from src.models.errors import AuthError


def test_get_bearer_token_uses_injected_credential(settings: Settings) -> None:
    cred = MagicMock()
    cred.get_token.return_value = AccessToken("abc", 9999999999)
    provider = FabricTokenProvider(settings, credential=cred)
    assert provider.get_bearer_token() == "abc"
    cred.get_token.assert_called_once()


def test_auth_error_on_failure(settings: Settings) -> None:
    cred = MagicMock()
    cred.get_token.side_effect = ClientAuthenticationError("boom")
    provider = FabricTokenProvider(settings, credential=cred)
    with pytest.raises(AuthError, match="Failed to acquire"):
        provider.get_token()


def test_build_credential_includes_spn_when_configured() -> None:
    s = Settings(
        fabric_workspace_id="11111111-1111-1111-1111-111111111111",
        fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
        azure_tenant_id="tenant",
        azure_client_id="client",
        azure_client_secret="secret",
    )
    with patch("src.auth.token_provider.ChainedTokenCredential") as chained:
        chained.side_effect = lambda *args: MagicMock(name="chain")
        FabricTokenProvider(s)
        assert chained.called
        creds = chained.call_args[0]
        assert len(creds) >= 2


def test_key_vault_secret_fetch() -> None:
    with patch("azure.keyvault.secrets.SecretClient") as sc_cls:
        secret = MagicMock()
        secret.value = "from-kv"
        sc_cls.return_value.get_secret.return_value = secret
        from src.auth.token_provider import _read_secret_from_key_vault

        assert _read_secret_from_key_vault("https://v.vault.azure.net/", "name", None) == "from-kv"
