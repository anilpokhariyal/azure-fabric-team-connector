"""Token acquisition with Managed Identity preferred and SPN fallback.

azure-identity already caches tokens and refreshes before expiry — no custom cache.
Fabric Data Agent currently documents SPN (not MI) for agent calls; MI is still used
to reach Key Vault for the SPN secret when AZURE_CLIENT_SECRET is unset.
"""

from __future__ import annotations

import logging
import os
from typing import Protocol

from azure.core.credentials import AccessToken, TokenCredential
from azure.core.exceptions import ClientAuthenticationError
from azure.identity import (
    ChainedTokenCredential,
    ClientSecretCredential,
    DefaultAzureCredential,
    ManagedIdentityCredential,
)

from src.config.settings import Settings
from src.models.errors import AuthError

logger = logging.getLogger(__name__)


class TokenProvider(Protocol):
    def get_token(self, *scopes: str) -> AccessToken: ...


class FabricTokenProvider:
    """Resolves a TokenCredential and returns Fabric-scoped access tokens."""

    def __init__(self, settings: Settings, credential: TokenCredential | None = None) -> None:
        self._settings = settings
        self._credential = credential or self._build_credential(settings)

    @staticmethod
    def _build_credential(settings: Settings) -> TokenCredential:
        chain: list[TokenCredential] = []

        mi_kwargs: dict[str, str] = {}
        if settings.azure_managed_identity_client_id:
            mi_kwargs["client_id"] = settings.azure_managed_identity_client_id
        mi_cred = ManagedIdentityCredential(**mi_kwargs)

        secret = settings.azure_client_secret
        if settings.key_vault_uri and settings.azure_client_id and settings.azure_tenant_id and not secret:
            secret = _read_secret_from_key_vault(
                settings.key_vault_uri,
                settings.key_vault_sp_secret_name,
                mi_kwargs.get("client_id"),
            )

        has_spn = bool(settings.azure_tenant_id and settings.azure_client_id and secret)
        # SPN env vars are consumed explicitly via ClientSecretCredential; don't double-pick them.
        default_cred = DefaultAzureCredential(
            exclude_environment_credential=has_spn,
            exclude_managed_identity_credential=True,
        )
        # ponytail: local Functions host loads SPN from local.settings.json; Fabric rejects
        # an unprovisioned SPN with 401 while `az login` works. Prefer user auth in Development
        # unless FABRIC_FORCE_SPN_AUTH=true (production path stays MI → SPN → Default).
        is_local_dev = os.getenv("AZURE_FUNCTIONS_ENVIRONMENT", "").lower() == "development"
        force_spn = os.getenv("FABRIC_FORCE_SPN_AUTH", "").lower() in {"1", "true", "yes"}
        use_spn = has_spn and (force_spn or not is_local_dev)
        spn_cred = (
            ClientSecretCredential(
                tenant_id=settings.azure_tenant_id,
                client_id=settings.azure_client_id,
                client_secret=secret,
            )
            if use_spn
            else None
        )

        if is_local_dev:
            chain.append(mi_cred)
            chain.append(default_cred)
            if spn_cred:
                chain.append(spn_cred)
        else:
            # ponytail: Fabric Data Agent authorizes the provisioned SPN, not the Function MI.
            if spn_cred:
                chain.append(spn_cred)
            chain.append(mi_cred)
            chain.append(default_cred)

        logger.info(
            "Auth chain built: %s",
            " → ".join(
                cred.__class__.__name__
                for cred in chain
            ),
        )
        return ChainedTokenCredential(*chain)

    def get_token(self, *scopes: str) -> AccessToken:
        scope_list = scopes or (self._settings.fabric_token_scope,)
        try:
            return self._credential.get_token(*scope_list)
        except ClientAuthenticationError as exc:
            raise AuthError(f"Failed to acquire Fabric token: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 — surface as auth failure at trust boundary
            raise AuthError(f"Unexpected auth failure: {exc}") from exc

    def get_bearer_token(self, *scopes: str) -> str:
        return self.get_token(*scopes).token

    @property
    def credential(self) -> TokenCredential:
        """Underlying credential for SDKs that accept TokenCredential (e.g. Kusto)."""
        return self._credential


def _read_secret_from_key_vault(vault_uri: str, secret_name: str, mi_client_id: str | None) -> str:
    """Fetch SPN client secret via Managed Identity. No secret material in code/config."""
    from azure.keyvault.secrets import SecretClient

    mi_kwargs: dict[str, str] = {}
    if mi_client_id:
        mi_kwargs["client_id"] = mi_client_id
    credential = ManagedIdentityCredential(**mi_kwargs)
    client = SecretClient(vault_url=vault_uri, credential=credential)
    secret = client.get_secret(secret_name)
    if not secret.value:
        raise AuthError(f"Key Vault secret '{secret_name}' is empty")
    logger.info("Loaded SPN secret '%s' from Key Vault", secret_name)
    return secret.value
