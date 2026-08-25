"""Application configuration loaded from environment / Key Vault references."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings. Azure App Settings / Key Vault refs map 1:1 to env vars."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Fabric Data Agent (MCP) — Eventhouse / KQL
    fabric_workspace_id: str = ""
    fabric_data_agent_id: str = ""
    fabric_api_base_url: str = "https://api.fabric.microsoft.com"
    # App-only token scope (smoke /api/chat without user bearer). KQL Data Agents reject SPN.
    fabric_token_scope: str = "https://api.fabric.microsoft.com/.default"
    # Delegated scope for Teams OAuth / OBO → Eventhouse Kusto (cluster audience).
    # Fabric MCP rejects 3P app user tokens (403); Eventhouse accepts cluster-scoped tokens.
    fabric_delegated_scope: str = (
        "https://trd-vn2fy8nz6cwhz9enh3.z9.kusto.fabric.microsoft.com/.default"
    )
    eventhouse_query_uri: str = "https://trd-vn2fy8nz6cwhz9enh3.z9.kusto.fabric.microsoft.com"
    eventhouse_database: str = "SalesEventhouse"

    # Auth — used for OBO + optional /api/chat SPN smoke
    azure_tenant_id: str | None = None
    azure_client_id: str | None = None
    azure_client_secret: str | None = None
    key_vault_uri: str | None = None
    key_vault_sp_secret_name: str = "fabric-sp-client-secret"
    azure_managed_identity_client_id: str | None = None

    # Observability
    applicationinsights_connection_string: str | None = None
    appinsights_instrumentationkey: str | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Chat / HTTP
    chat_max_question_length: int = Field(default=2000, ge=1, le=32_000)
    chat_request_timeout_seconds: float = Field(default=120.0, gt=0)
    chat_max_retries: int = Field(default=3, ge=0, le=10)
    rate_limit_requests_per_minute: int = Field(default=60, ge=1)
    cors_allowed_origins: str = "*"
    require_function_key: bool = True

    # Microsoft Teams bot (Bot Framework) — /api/messages
    microsoft_app_id: str | None = None
    microsoft_app_password: str | None = None
    # Bot OAuth connection (Azure Bot → OAuth Connection Settings)
    bot_oauth_connection_name: str = "FabricUserAuth"
    # Optional separate OBO app (defaults to bot / AZURE_CLIENT_* credentials)
    obo_client_id: str | None = None
    obo_client_secret: str | None = None
    # When true, OBO-exchange bot tokens that are not already Fabric-scoped
    teams_user_token_obo: bool = True

    @field_validator("fabric_workspace_id", "fabric_data_agent_id", mode="before")
    @classmethod
    def _strip_optional(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @property
    def fabric_mcp_url(self) -> str:
        return (
            f"{self.fabric_api_base_url.rstrip('/')}/v1/mcp/workspaces/"
            f"{self.fabric_workspace_id}/dataagents/{self.fabric_data_agent_id}/agent"
        )

    @property
    def cors_origins(self) -> list[str]:
        if self.cors_allowed_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def has_service_principal_env(self) -> bool:
        return bool(self.azure_tenant_id and self.azure_client_id and self.azure_client_secret)

    @property
    def teams_bot_enabled(self) -> bool:
        return bool(self.microsoft_app_id and self.microsoft_app_password)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings singleton. Clear with get_settings.cache_clear() in tests."""
    return Settings()  # type: ignore[call-arg]
