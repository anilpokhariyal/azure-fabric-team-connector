"""Composition root — builds wired services for the Function host."""

from __future__ import annotations

from functools import lru_cache

from src.auth.token_provider import FabricTokenProvider
from src.clients.eventhouse_client import EventhouseClient
from src.clients.fabric_agent_client import FabricAgentClient
from src.config.settings import Settings, get_settings
from src.models.errors import FabricAgentError
from src.services.chat_service import ChatService
from src.utils.rate_limit import RateLimiter


@lru_cache(maxsize=1)
def get_container() -> AppContainer:
    return AppContainer(get_settings())


class AppContainer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.token_provider = FabricTokenProvider(settings)
        if not (settings.fabric_workspace_id and settings.fabric_data_agent_id):
            raise FabricAgentError(
                "FABRIC_WORKSPACE_ID and FABRIC_DATA_AGENT_ID are required",
                retryable=False,
            )
        # /api/chat still uses Fabric Data Agent MCP (works with az CLI-style tokens).
        agent = FabricAgentClient(settings, self.token_provider)
        self.fabric_client = agent
        self.chat_service = ChatService(settings, agent)
        # Teams: Eventhouse KQL with user cluster token (MCP returns 403 for 3P app tokens).
        self.teams_chat_service = ChatService(settings, EventhouseClient(settings))
        self.rate_limiter = RateLimiter(settings.rate_limit_requests_per_minute)
        self.teams_uses_user_token = True

    def reset_for_tests(self) -> None:
        get_container.cache_clear()
        get_settings.cache_clear()
