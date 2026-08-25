"""Chat service tests."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from src.config.settings import Settings
from src.models.chat import ChatRequest
from src.services.chat_service import ChatService


@pytest.mark.asyncio
async def test_chat_service_answer(settings: Settings) -> None:
    agent = AsyncMock()
    agent.ask.return_value = "42 units sold"
    # no ask_with_token → falls through to ask
    del agent.ask_with_token
    svc = ChatService(settings, agent)
    resp = await svc.answer(
        ChatRequest(question="How many sold?"),
        request_id="r",
        correlation_id="c",
    )
    assert resp.success is True
    assert resp.answer == "42 units sold"
    assert resp.request_id == "r"
    assert resp.execution_ms is not None


@pytest.mark.asyncio
async def test_chat_service_uses_user_token(settings: Settings) -> None:
    agent = AsyncMock()
    agent.ask_with_token = AsyncMock(return_value="10,460")
    svc = ChatService(settings, agent)
    resp = await svc.answer(
        ChatRequest(question="total?"),
        request_id="r",
        correlation_id="c",
        bearer_token="user-jwt",
    )
    assert resp.answer == "10,460"
    agent.ask_with_token.assert_awaited_once_with("total?", "user-jwt")
    agent.ask.assert_not_called()
