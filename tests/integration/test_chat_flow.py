"""Integration-style tests with mocked Fabric + auth boundaries."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from azure.core.credentials import AccessToken

from src.auth.token_provider import FabricTokenProvider
from src.clients.fabric_agent_client import FabricAgentClient
from src.config.settings import Settings
from src.models.chat import ChatRequest
from src.services.chat_service import ChatService


class StubAgent:
    def __init__(self, answer: str = "integrated answer") -> None:
        self.answer = answer
        self.calls: list[str] = []

    async def ask(self, question: str) -> str:
        self.calls.append(question)
        return self.answer


@pytest.mark.asyncio
async def test_end_to_end_service_path(settings: Settings) -> None:
    agent = StubAgent("Sales were $1.2M last month")
    svc = ChatService(settings, agent)
    result = await svc.answer(
        ChatRequest(question="Show me total sales last month"),
        request_id="req-1",
        correlation_id="corr-1",
    )
    assert result.success
    assert "1.2M" in (result.answer or "")
    assert agent.calls == ["Show me total sales last month"]


def test_token_provider_protocol(settings: Settings) -> None:
    cred = MagicMock()
    cred.get_token.return_value = AccessToken("tok", 9999999999)
    provider = FabricTokenProvider(settings, credential=cred)
    client = FabricAgentClient(settings, provider)
    assert client._mcp_url.startswith("https://")
