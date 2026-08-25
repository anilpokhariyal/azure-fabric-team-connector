"""Extra coverage for error paths and DI container."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.api.dependencies import AppContainer, get_container
from src.api.http import error_response
from src.clients.fabric_agent_client import FabricAgentClient
from src.config.settings import Settings, get_settings
from src.models.errors import FabricAgentError
from src.utils.logging import ContextFilter


@pytest.mark.asyncio
async def test_ask_tool_error_and_empty(settings: Settings, mock_token_provider: MagicMock) -> None:
    tool = SimpleNamespace(
        name="ask",
        inputSchema={"properties": {"question": {"type": "string"}}},
    )

    class _CM:
        def __init__(self, value):
            self._value = value

        async def __aenter__(self):
            return self._value

        async def __aexit__(self, *args):
            return False

    session_err = AsyncMock()
    session_err.initialize = AsyncMock()
    session_err.list_tools = AsyncMock(return_value=SimpleNamespace(tools=[tool]))
    session_err.call_tool = AsyncMock(
        return_value=SimpleNamespace(isError=True, content=[SimpleNamespace(text="boom")])
    )
    client = FabricAgentClient(settings, mock_token_provider)
    with (
        patch("mcp.client.streamable_http.streamablehttp_client", return_value=_CM((None, None, None))),
        patch("mcp.ClientSession", return_value=_CM(session_err)),
        pytest.raises(FabricAgentError, match="tool error"),
    ):
        await client.ask("q")

    session_empty = AsyncMock()
    session_empty.initialize = AsyncMock()
    session_empty.list_tools = AsyncMock(return_value=SimpleNamespace(tools=[tool]))
    session_empty.call_tool = AsyncMock(
        return_value=SimpleNamespace(isError=False, content=[])
    )
    with (
        patch("mcp.client.streamable_http.streamablehttp_client", return_value=_CM((None, None, None))),
        patch("mcp.ClientSession", return_value=_CM(session_empty)),
        pytest.raises(FabricAgentError, match="empty answer"),
    ):
        await client.ask("q")

    session_noschema = AsyncMock()
    session_noschema.initialize = AsyncMock()
    session_noschema.list_tools = AsyncMock(
        return_value=SimpleNamespace(tools=[SimpleNamespace(name="ask", inputSchema={})])
    )
    with (
        patch("mcp.client.streamable_http.streamablehttp_client", return_value=_CM((None, None, None))),
        patch("mcp.ClientSession", return_value=_CM(session_noschema)),
        pytest.raises(FabricAgentError, match="input schema"),
    ):
        await client.ask("q")


def test_container_and_logging_filter(settings: Settings) -> None:
    get_settings.cache_clear()
    get_container.cache_clear()
    with patch("src.api.dependencies.FabricTokenProvider"), patch(
        "src.api.dependencies.FabricAgentClient"
    ):
        c = get_container()
        assert isinstance(c, AppContainer)
        assert c.teams_uses_user_token is True
        c.reset_for_tests()

    record = logging.LogRecord("n", logging.INFO, __file__, 1, "msg", (), None)
    assert ContextFilter().filter(record) is True
    assert record.request_id == "-"

    resp = error_response(RuntimeError("x"), settings=settings, request_id="r", correlation_id="c")
    assert resp.status_code == 500


def test_container_requires_fabric_ids() -> None:
    with pytest.raises(FabricAgentError, match="FABRIC_WORKSPACE_ID"):
        AppContainer(Settings(fabric_workspace_id="", fabric_data_agent_id=""))
