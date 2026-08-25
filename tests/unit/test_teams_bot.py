"""Teams bot unit tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from botbuilder.schema import ActionTypes, ActivityTypes

from src.config.settings import Settings
from src.models.errors import AuthError as AppAuthError
from src.models.errors import FabricAgentError
from src.teams.bot import FabricAgentBot, process_teams_activity


def _settings(**kwargs) -> Settings:
    base = dict(
        fabric_workspace_id="11111111-1111-1111-1111-111111111111",
        fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
        microsoft_app_id="bot-app-id",
        microsoft_app_password="bot-secret",
        azure_tenant_id="tenant",
    )
    base.update(kwargs)
    return Settings(**base)


def _message_turn(text: str = "total sales") -> MagicMock:
    turn = MagicMock()
    turn.activity.type = ActivityTypes.message
    turn.activity.text = text
    turn.activity.from_property = MagicMock(id="user-1")
    turn.activity.id = "act-1"
    turn.activity.name = None
    turn.send_activity = AsyncMock()
    return turn


@pytest.fixture
def bot_settings() -> Settings:
    return _settings()


@pytest.mark.asyncio
async def test_process_teams_activity_not_configured(settings: Settings) -> None:
    status, body = await process_teams_activity(
        {},
        "Bearer x",
        settings,
        MagicMock(),
        MagicMock(),
    )
    assert status == 503
    assert body is not None
    assert "not configured" in body


@pytest.mark.asyncio
async def test_bot_sends_answer() -> None:
    chat = MagicMock()
    answer = MagicMock()
    answer.answer = "8,150"
    chat.answer = AsyncMock(return_value=answer)
    limiter = MagicMock()
    limiter.allow.return_value = True
    turn = _message_turn("total sales last month")
    await FabricAgentBot(chat, limiter, _settings(), use_user_token=False).on_turn(turn)
    assert turn.send_activity.await_count >= 2
    assert turn.send_activity.await_args_list[-1].args[0] == "8,150"


@pytest.mark.asyncio
async def test_bot_handles_app_error() -> None:
    chat = MagicMock()
    chat.answer = AsyncMock(side_effect=FabricAgentError("boom"))
    limiter = MagicMock()
    limiter.allow.return_value = True
    turn = _message_turn("hello")
    await FabricAgentBot(chat, limiter, _settings(), use_user_token=False).on_turn(turn)
    assert "fabric_agent_error" in turn.send_activity.await_args.args[0]


@pytest.mark.asyncio
async def test_bot_passes_user_fabric_token() -> None:
    chat = MagicMock()
    answer = MagicMock()
    answer.answer = "10,460"
    chat.answer = AsyncMock(return_value=answer)
    limiter = MagicMock()
    limiter.allow.return_value = True
    turn = _message_turn()
    bot = FabricAgentBot(chat, limiter, _settings(teams_user_token_obo=False), use_user_token=True)
    with patch.object(bot, "_resolve_fabric_user_token", AsyncMock(return_value="fabric-user-jwt")):
        await bot.on_turn(turn)
    assert chat.answer.await_args.kwargs["bearer_token"] == "fabric-user-jwt"
    assert turn.send_activity.await_count >= 2
    assert turn.send_activity.await_args_list[-1].args[0] == "10,460"


@pytest.mark.asyncio
async def test_bot_welcome_and_empty_and_rate_limit() -> None:
    chat = MagicMock()
    limiter = MagicMock()
    limiter.allow.return_value = False
    bot = FabricAgentBot(chat, limiter, _settings(), use_user_token=False)

    turn = MagicMock()
    turn.activity.type = ActivityTypes.conversation_update
    member = MagicMock()
    member.id = "u1"
    turn.activity.members_added = [member]
    turn.activity.recipient = MagicMock(id="bot")
    turn.send_activity = AsyncMock()
    await bot.on_turn(turn)
    assert turn.send_activity.await_count == 1

    turn2 = _message_turn("")
    await bot.on_turn(turn2)
    assert "Send a question" in turn2.send_activity.await_args.args[0]

    turn3 = _message_turn("q")
    await bot.on_turn(turn3)
    assert "Too many requests" in turn3.send_activity.await_args.args[0]


@pytest.mark.asyncio
async def test_bot_invoke_ack() -> None:
    bot = FabricAgentBot(MagicMock(), MagicMock(), _settings())
    turn = MagicMock()
    turn.activity.type = ActivityTypes.invoke
    turn.activity.name = "signin/verifyState"
    turn.activity.value = {"state": "123456"}
    turn.send_activity = AsyncMock()
    with patch.object(bot, "_try_get_user_token", AsyncMock(return_value="tok")):
        await bot.on_turn(turn)
    # First activity must be invokeResponse 200 (Teams UI fails without it)
    first = turn.send_activity.await_args_list[0].args[0]
    assert first.type == ActivityTypes.invoke_response
    assert first.value.status == 200
    assert "Signed in" in turn.send_activity.await_args_list[1].args[0]


@pytest.mark.asyncio
async def test_bot_signin_failure_logged() -> None:
    bot = FabricAgentBot(MagicMock(), MagicMock(), _settings())
    turn = MagicMock()
    turn.activity.type = ActivityTypes.invoke
    turn.activity.name = "signin/failure"
    turn.activity.value = {"errorCode": "resourcematchfailed", "message": "Resource match failed"}
    turn.send_activity = AsyncMock()
    await bot.on_turn(turn)
    assert turn.send_activity.await_args_list[0].args[0].type == ActivityTypes.invoke_response
    assert "Sign-in failed" in turn.send_activity.await_args_list[1].args[0]


@pytest.mark.asyncio
async def test_bot_magic_code() -> None:
    bot = FabricAgentBot(MagicMock(), MagicMock(), _settings())
    turn = _message_turn("123456")
    with patch.object(bot, "_try_get_user_token", AsyncMock(return_value="tok")):
        await bot.on_turn(turn)
    assert "Signed in" in turn.send_activity.await_args.args[0]
    turn2 = _message_turn("654321")
    with patch.object(bot, "_try_get_user_token", AsyncMock(return_value=None)):
        await bot.on_turn(turn2)
    assert "not accepted" in turn2.send_activity.await_args.args[0]


@pytest.mark.asyncio
async def test_resolve_sends_oauth_when_missing() -> None:
    bot = FabricAgentBot(MagicMock(), MagicMock(), _settings())
    turn = _message_turn()
    with (
        patch.object(bot, "_try_get_user_token", AsyncMock(return_value=None)),
        patch.object(bot, "_send_oauth_card", AsyncMock()) as card,
    ):
        assert await bot._resolve_fabric_user_token(turn) is None
        card.assert_awaited_once()
        assert "sign in" in turn.send_activity.await_args.args[0].lower()


@pytest.mark.asyncio
async def test_resolve_rejects_powerbi_token() -> None:
    bot = FabricAgentBot(MagicMock(), MagicMock(), _settings(teams_user_token_obo=True))
    turn = _message_turn()
    with (
        patch.object(bot, "_try_get_user_token", AsyncMock(return_value="pbi-tok")),
        patch(
            "src.teams.bot.describe_token",
            return_value="aud=https://analysis.windows.net/powerbi/api scp=Item.Read.All",
        ),
        patch("src.teams.bot.token_looks_like_fabric", return_value=False),
        patch.object(bot, "_sign_out", AsyncMock()) as sign_out,
        patch.object(bot, "_send_oauth_card", AsyncMock()) as card,
    ):
        assert await bot._resolve_fabric_user_token(turn) is None
        sign_out.assert_awaited_once()
        card.assert_awaited_once()
        assert "sign in again" in turn.send_activity.await_args.args[0].lower()


@pytest.mark.asyncio
async def test_resolve_uses_fabric_token_and_obo() -> None:
    bot = FabricAgentBot(MagicMock(), MagicMock(), _settings(teams_user_token_obo=True))
    turn = _message_turn()
    with (
        patch.object(bot, "_try_get_user_token", AsyncMock(return_value="raw")),
        patch("src.teams.bot.token_looks_like_fabric", return_value=True),
    ):
        assert await bot._resolve_fabric_user_token(turn) == "raw"

    with (
        patch.object(bot, "_try_get_user_token", AsyncMock(return_value="raw")),
        patch("src.teams.bot.token_looks_like_fabric", side_effect=lambda t: t == "fabric-tok"),
        patch("src.teams.bot.exchange_for_fabric_token", return_value="fabric-tok") as obo,
        patch("src.teams.bot.describe_token", return_value="aud=api://bot"),
    ):
        assert await bot._resolve_fabric_user_token(turn) == "fabric-tok"
        obo.assert_called_once()

    with (
        patch.object(bot, "_try_get_user_token", AsyncMock(return_value="raw")),
        patch("src.teams.bot.token_looks_like_fabric", return_value=False),
        patch("src.teams.bot.exchange_for_fabric_token", side_effect=AppAuthError("nope")),
        patch("src.teams.bot.describe_token", return_value="aud=api://bot"),
        patch.object(bot, "_sign_out", AsyncMock()) as sign_out,
        patch.object(bot, "_send_oauth_card", AsyncMock()) as card,
    ):
        assert await bot._resolve_fabric_user_token(turn) is None
        sign_out.assert_awaited_once()
        card.assert_awaited_once()
        assert "sign in again" in turn.send_activity.await_args.args[0].lower() or "eventhouse" in turn.send_activity.await_args.args[0].lower()

    bot2 = FabricAgentBot(MagicMock(), MagicMock(), _settings(teams_user_token_obo=False))
    turn2 = _message_turn()
    with (
        patch.object(bot2, "_try_get_user_token", AsyncMock(return_value="raw")),
        patch("src.teams.bot.token_looks_like_fabric", return_value=False),
        patch("src.teams.bot.describe_token", return_value="aud=api://bot"),
        patch.object(bot2, "_sign_out", AsyncMock()),
        patch.object(bot2, "_send_oauth_card", AsyncMock()),
    ):
        assert await bot2._resolve_fabric_user_token(turn2) is None
        assert "Eventhouse" in turn2.send_activity.await_args.args[0]


@pytest.mark.asyncio
async def test_try_get_user_token_and_oauth_card() -> None:
    bot = FabricAgentBot(MagicMock(), MagicMock(), _settings())
    turn = _message_turn()
    turn.adapter = MagicMock()
    del turn.adapter.get_user_token
    assert await bot._try_get_user_token(turn) is None

    turn.adapter = MagicMock()
    turn.adapter.get_user_token = AsyncMock(return_value=MagicMock(token="t1"))
    turn.adapter.get_oauth_sign_in_link = AsyncMock(return_value="https://login")
    assert await bot._try_get_user_token(turn) == "t1"
    await bot._send_oauth_card(turn)
    card_activity = turn.send_activity.await_args_list[-1].args[0]
    btn = card_activity.attachments[0].content.buttons[0]
    assert btn.type == ActionTypes.open_url
    assert btn.value == "https://login"


@pytest.mark.asyncio
async def test_process_teams_activity_delegates_to_adapter(bot_settings: Settings) -> None:
    adapter = MagicMock()
    adapter.process_activity = AsyncMock(return_value=None)
    with patch("src.teams.bot._adapter", return_value=adapter):
        status, body = await process_teams_activity(
            {"type": "message", "text": "hi"},
            "Bearer token",
            bot_settings,
            MagicMock(),
            MagicMock(),
        )
    assert status == 201
    assert body is None
    adapter.process_activity.assert_awaited_once()
