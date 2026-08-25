"""Fabric Data Agent client via MCP (streamable HTTP).

https://api.fabric.microsoft.com/v1/mcp/workspaces/{ws}/dataagents/{id}/agent
"""

from __future__ import annotations

import asyncio
import logging
from typing import Protocol

from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from src.auth.obo import describe_token
from src.auth.token_provider import FabricTokenProvider
from src.config.settings import Settings
from src.models.errors import FabricAgentError, FabricAgentTimeoutError

logger = logging.getLogger(__name__)


class AgentClientProtocol(Protocol):
    async def ask(self, question: str) -> str: ...


def _is_retryable(exc: BaseException) -> bool:
    return isinstance(exc, FabricAgentError) and getattr(exc, "retryable", False)


class FabricAgentClient:
    """Queries a published Fabric Data Agent over MCP."""

    def __init__(
        self,
        settings: Settings,
        token_provider: FabricTokenProvider,
    ) -> None:
        self._settings = settings
        self._tokens = token_provider
        self._mcp_url = settings.fabric_mcp_url

    async def ask(self, question: str) -> str:
        return await self._ask_with_bearer(question, self._tokens.get_bearer_token())

    async def ask_with_token(self, question: str, bearer_token: str) -> str:
        """Call MCP as the signed-in user (Teams OAuth / OBO Fabric token)."""
        return await self._ask_with_bearer(question, bearer_token)

    async def _ask_with_bearer(self, question: str, bearer_token: str) -> str:
        timeout = self._settings.chat_request_timeout_seconds
        attempts = max(1, self._settings.chat_max_retries + 1)

        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(attempts),
            wait=wait_exponential_jitter(initial=1, max=20),
            retry=retry_if_exception(_is_retryable),
            reraise=True,
        ):
            with attempt:
                try:
                    return await asyncio.wait_for(
                        self._ask_once(question, bearer_token), timeout=timeout
                    )
                except TimeoutError as exc:
                    raise FabricAgentTimeoutError() from exc

        raise FabricAgentError("Exhausted retries calling Fabric agent")  # pragma: no cover

    async def _ask_once(self, question: str, bearer_token: str) -> str:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        headers = {"Authorization": f"Bearer {bearer_token}"}
        logger.info(
            "Calling Fabric MCP endpoint workspace=%s token=%s",
            self._settings.fabric_workspace_id,
            describe_token(bearer_token),
        )

        try:
            async with streamablehttp_client(self._mcp_url, headers=headers) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    if not tools.tools:
                        raise FabricAgentError("Fabric data agent exposed no MCP tools")

                    tool = tools.tools[0]
                    props = (tool.inputSchema or {}).get("properties") or {}
                    if not props:
                        raise FabricAgentError("Fabric MCP tool has no input schema")
                    question_arg = next(iter(props))

                    result = await session.call_tool(tool.name, {question_arg: question})
                    if getattr(result, "isError", False):
                        detail = _text_from_content(result.content) or "tool returned isError"
                        raise FabricAgentError(f"Fabric agent tool error: {detail}", retryable=False)

                    answer = _text_from_content(result.content)
                    if not answer:
                        raise FabricAgentError("Fabric agent returned an empty answer")
                    return answer
        except FabricAgentError:
            raise
        except TimeoutError:
            raise
        except Exception as exc:  # noqa: BLE001
            detail = _format_exc(exc)
            retryable = _looks_transient(exc) or "500" in detail or "502" in detail or "503" in detail
            logger.exception("Fabric MCP call failed (retryable=%s) detail=%s", retryable, detail)
            raise FabricAgentError(detail, retryable=retryable) from exc


def _format_exc(exc: BaseException) -> str:
    """Flatten ExceptionGroup / TaskGroup into a readable one-liner."""
    parts: list[str] = [f"{type(exc).__name__}: {exc}"]
    group = getattr(exc, "exceptions", None)
    if group:
        for sub in group:
            parts.append(f"{type(sub).__name__}: {sub}")
            cause = sub.__cause__ or sub.__context__
            if cause:
                parts.append(f"cause={type(cause).__name__}: {cause}")
    return " | ".join(parts)[:800]


def _text_from_content(content: list | None) -> str:
    if not content:
        return ""
    parts: list[str] = []
    for block in content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
        elif isinstance(block, dict) and block.get("text"):
            parts.append(str(block["text"]))
    return "\n".join(parts).strip()


def _looks_transient(exc: BaseException) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    needles = ("timeout", "temporar", "unavailable", "429", "502", "503", "504", "connection reset")
    return any(n in name or n in msg for n in needles)
