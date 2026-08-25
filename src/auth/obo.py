"""Exchange a Teams SSO / bot API token for a Fabric delegated token (OBO)."""

from __future__ import annotations

import logging

from src.config.settings import Settings
from src.models.errors import AuthError

logger = logging.getLogger(__name__)


def exchange_for_fabric_token(user_assertion: str, settings: Settings) -> str:
    """OBO: user token (bot API audience) → Fabric user_impersonation token."""
    tenant = settings.azure_tenant_id
    client_id = settings.obo_client_id or settings.microsoft_app_id or settings.azure_client_id
    client_secret = settings.obo_client_secret or settings.microsoft_app_password or settings.azure_client_secret
    if not (tenant and client_id and client_secret):
        raise AuthError(
            "OBO requires tenant + client id + secret "
            "(OBO_CLIENT_* or MICROSOFT_APP_* / AZURE_CLIENT_*)"
        )

    scope = settings.fabric_delegated_scope
    try:
        from msal import ConfidentialClientApplication
    except ImportError as exc:  # pragma: no cover
        raise AuthError("msal package is required for OBO token exchange") from exc

    app = ConfidentialClientApplication(
        client_id,
        authority=f"https://login.microsoftonline.com/{tenant}",
        client_credential=client_secret,
    )
    result = app.acquire_token_on_behalf_of(
        user_assertion=user_assertion,
        scopes=[scope],
    )
    if "access_token" not in result:
        err = result.get("error_description") or result.get("error") or "unknown OBO error"
        logger.error("OBO failed: %s", err)
        raise AuthError(f"Failed to exchange user token for Fabric: {err}")
    return result["access_token"]


def token_looks_like_fabric(token: str) -> bool:
    """True when token audience is the Eventhouse Kusto cluster (required for KQL)."""
    try:
        import base64
        import json

        parts = token.split(".")
        if len(parts) < 2:
            return False
        pad = "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + pad))
        aud = payload.get("aud")
        values = aud if isinstance(aud, list) else [aud]
        for a in values:
            if "kusto.fabric.microsoft.com" in str(a or "").lower():
                return True
        return False
    except Exception:  # noqa: BLE001
        return False


def describe_token(token: str) -> str:
    """Safe JWT claim summary for logs (never logs the token)."""
    try:
        import base64
        import json

        parts = token.split(".")
        if len(parts) < 2:
            return "not-jwt"
        pad = "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + pad))
        aud = payload.get("aud")
        return (
            f"aud={aud} scp={payload.get('scp') or payload.get('roles')} "
            f"oid={payload.get('oid')} upn={payload.get('upn') or payload.get('preferred_username')}"
        )
    except Exception as exc:  # noqa: BLE001
        return f"unreadable:{type(exc).__name__}"
