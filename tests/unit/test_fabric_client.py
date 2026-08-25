"""Fabric agent client unit tests with mocked MCP session."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.clients.fabric_agent_client import FabricAgentClient, _looks_transient, _text_from_content
from src.config.settings import Settings
from src.models.errors import FabricAgentError, FabricAgentTimeoutError


class _FakeCM:
    def __init__(self, value):
        self._value = value

    async def __aenter__(self):
        return self._value

    async def __aexit__(self, *args):
        return False


@pytest.mark.asyncio
async def test_ask_success(settings: Settings, mock_token_provider: MagicMock) -> None:
    tool = SimpleNamespace(
        name="ask_data_agent",
        inputSchema={"properties": {"question": {"type": "string"}}},
    )
    session = AsyncMock()
    session.initialize = AsyncMock()
    session.list_tools = AsyncMock(return_value=SimpleNamespace(tools=[tool]))
    session.call_tool = AsyncMock(
        return_value=SimpleNamespace(
            isError=False,
            content=[SimpleNamespace(type="text", text="Total sales: $42")],
        )
    )

    client = FabricAgentClient(settings, mock_token_provider)

    with (
        patch("mcp.client.streamable_http.streamablehttp_client", return_value=_FakeCM((None, None, None))),
        patch("mcp.ClientSession", return_value=_FakeCM(session)),
    ):
        answer = await client.ask("Show sales")

    assert "42" in answer
    session.call_tool.assert_awaited()


@pytest.mark.asyncio
async def test_ask_empty_tools(settings: Settings, mock_token_provider: MagicMock) -> None:
    session = AsyncMock()
    session.initialize = AsyncMock()
    session.list_tools = AsyncMock(return_value=SimpleNamespace(tools=[]))
    client = FabricAgentClient(settings, mock_token_provider)

    with (
        patch("mcp.client.streamable_http.streamablehttp_client", return_value=_FakeCM((None, None, None))),
        patch("mcp.ClientSession", return_value=_FakeCM(session)),
        pytest.raises(FabricAgentError, match="no MCP tools"),
    ):
        await client.ask("q")


@pytest.mark.asyncio
async def test_ask_timeout(settings: Settings, mock_token_provider: MagicMock) -> None:
    settings.chat_request_timeout_seconds = 0.01
    settings.chat_max_retries = 0
    client = FabricAgentClient(settings, mock_token_provider)

    async def hang(_question: str, _bearer: str = "") -> str:
        import asyncio

        await asyncio.sleep(1)
        return "unreachable"

    with (
        patch.object(client, "_ask_once", side_effect=hang),
        pytest.raises(FabricAgentTimeoutError),
    ):
        await client.ask("q")


@pytest.mark.asyncio
async def test_ask_with_token_uses_bearer(settings: Settings, mock_token_provider: MagicMock) -> None:
    tool = SimpleNamespace(
        name="ask_data_agent",
        inputSchema={"properties": {"question": {"type": "string"}}},
    )
    session = AsyncMock()
    session.initialize = AsyncMock()
    session.list_tools = AsyncMock(return_value=SimpleNamespace(tools=[tool]))
    session.call_tool = AsyncMock(
        return_value=SimpleNamespace(
            isError=False,
            content=[SimpleNamespace(type="text", text="Total: 10460")],
        )
    )
    client = FabricAgentClient(settings, mock_token_provider)
    captured = {}

    def fake_streamable(url, headers=None):
        captured["auth"] = (headers or {}).get("Authorization")
        return _FakeCM((None, None, None))

    with (
        patch("mcp.client.streamable_http.streamablehttp_client", side_effect=fake_streamable),
        patch("mcp.ClientSession", return_value=_FakeCM(session)),
    ):
        answer = await client.ask_with_token("Show sales", "user-fabric-token")

    assert "10460" in answer
    assert captured["auth"] == "Bearer user-fabric-token"
    mock_token_provider.get_bearer_token.assert_not_called()


def test_text_helpers() -> None:
    assert _text_from_content([SimpleNamespace(text="a"), {"text": "b"}]) == "a\nb"
    assert _text_from_content(None) == ""
    assert _looks_transient(Exception("503 unavailable"))
    assert not _looks_transient(Exception("bad request"))
