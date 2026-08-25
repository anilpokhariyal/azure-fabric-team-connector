"""Acquire a Fabric/Power BI *user* token for /api/chat.

A Function cannot mint a user token alone. Options:
1) Device-code sign-in (interactive, for Postman/curl testing)
2) OBO exchange when the caller already has a user assertion
"""

from __future__ import annotations

import logging
from typing import Any

from src.auth.obo import exchange_for_fabric_token
from src.config.settings import Settings
from src.models.errors import AuthError, ValidationError

logger = logging.getLogger(__name__)


def _public_client(settings: Settings):
    try:
        from msal import PublicClientApplication
    except ImportError as exc:  # pragma: no cover
        raise AuthError("msal package is required for device-code login") from exc

    client_id = settings.microsoft_app_id or settings.azure_client_id
    tenant = settings.azure_tenant_id
    if not (client_id and tenant):
        raise AuthError(
            "Device-code login requires AZURE_TENANT_ID and MICROSOFT_APP_ID (or AZURE_CLIENT_ID). "
            "Enable 'Allow public client flows' on that Entra app."
        )
    return PublicClientApplication(
        client_id,
        authority=f"https://login.microsoftonline.com/{tenant}",
    )


def _scopes(settings: Settings) -> list[str]:
    scope = settings.fabric_delegated_scope
    return [scope]


def start_device_login(settings: Settings) -> dict[str, Any]:
    """Begin Entra device-code flow; caller signs in at verification_uri."""
    app = _public_client(settings)
    flow = app.initiate_device_flow(scopes=_scopes(settings))
    if "user_code" not in flow:
        raise AuthError(f"Failed to start device login: {flow.get('error_description') or flow}")
    return {
        "status": "pending",
        "message": flow.get("message"),
        "user_code": flow.get("user_code"),
        "verification_uri": flow.get("verification_uri") or flow.get("verification_uri_complete"),
        "expires_in": flow.get("expires_in"),
        "interval": flow.get("interval", 5),
        # Client must POST this blob back to /api/token to finish login
        "flow": flow,
    }


def poll_device_login(settings: Settings, flow: dict[str, Any]) -> dict[str, Any]:
    """One poll of device-code flow. Returns pending or access_token."""
    if not isinstance(flow, dict) or "device_code" not in flow:
        raise ValidationError("body.flow is required (from the start-device-login response)")
    app = _public_client(settings)
    result = app.acquire_token_by_device_flow(flow, timeout=1)  # type: ignore[arg-type]
    if "access_token" in result:
        return {
            "status": "ready",
            "token_type": "Bearer",
            "access_token": result["access_token"],
            "expires_in": result.get("expires_in"),
            "scope": result.get("scope"),
        }
    err = result.get("error")
    if err in {"authorization_pending", "slow_down"}:
        return {"status": "pending", "error": err}
    detail = result.get("error_description") or err or "device login failed"
    raise AuthError(f"Device login failed: {detail}")


def exchange_assertion(settings: Settings, user_assertion: str) -> dict[str, Any]:
    """OBO: existing user token → Fabric/Power BI delegated token."""
    token = exchange_for_fabric_token(user_assertion, settings)
    return {
        "status": "ready",
        "token_type": "Bearer",
        "access_token": token,
    }
