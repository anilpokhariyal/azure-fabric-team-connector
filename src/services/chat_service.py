"""Chat orchestration service."""

from __future__ import annotations

import logging

from src.clients.fabric_agent_client import AgentClientProtocol
from src.config.settings import Settings
from src.models.chat import ChatRequest, ChatResponse
from src.utils.logging import timed_operation

logger = logging.getLogger(__name__)


class ChatService:
    def __init__(self, settings: Settings, agent_client: AgentClientProtocol) -> None:
        self._settings = settings
        self._agent = agent_client

    async def answer(
        self,
        request: ChatRequest,
        *,
        request_id: str,
        correlation_id: str,
        bearer_token: str | None = None,
    ) -> ChatResponse:
        with timed_operation(logger, "chat.answer") as timing:
            if bearer_token and hasattr(self._agent, "ask_with_token"):
                answer = await self._agent.ask_with_token(request.question, bearer_token)
            else:
                answer = await self._agent.ask(request.question)
        return ChatResponse(
            success=True,
            answer=answer,
            request_id=request_id,
            correlation_id=correlation_id,
            execution_ms=timing["execution_ms"],
        )
