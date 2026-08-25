"""HTTP helper and function endpoint tests."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import azure.functions as func
import pytest

from src.api.http import cors_headers, error_response, json_response
from src.config.settings import Settings
from src.models.errors import ValidationError


def test_cors_and_json(settings: Settings) -> None:
    headers = cors_headers(settings, origin="https://app.example")
    assert headers["Access-Control-Allow-Origin"] == "*"
    assert "Strict-Transport-Security" in headers
    resp = json_response({"ok": True}, status=200, settings=settings)
    assert resp.status_code == 200
    err = error_response(ValidationError("bad"), settings=settings, request_id="r", correlation_id="c")
    assert err.status_code == 400
    body = json.loads(err.get_body())
    assert body["success"] is False


def test_cors_specific_origin() -> None:
    s = Settings(
        fabric_workspace_id="11111111-1111-1111-1111-111111111111",
        fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
        cors_allowed_origins="https://a.com,https://b.com",
    )
    assert cors_headers(s, "https://b.com")["Access-Control-Allow-Origin"] == "https://b.com"
    assert cors_headers(s, "https://evil.com")["Access-Control-Allow-Origin"] == "https://a.com"


@pytest.mark.asyncio
async def test_chat_endpoint_success(settings: Settings, sample_question: dict) -> None:
    from function_app import chat

    mock_container = MagicMock()
    mock_container.settings = settings
    mock_container.rate_limiter.allow.return_value = True
    mock_container.chat_service.answer = AsyncMock(
        return_value=MagicMock(
            to_dict=lambda: {
                "success": True,
                "answer": "ok",
                "request_id": "r",
                "correlation_id": "c",
            }
        )
    )

    req = func.HttpRequest(
        method="POST",
        url="/api/chat",
        body=json.dumps(sample_question).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer user-tok"},
    )

    with patch("function_app.get_container", return_value=mock_container):
        resp = await chat(req)

    assert resp.status_code == 200
    assert json.loads(resp.get_body())["success"] is True


@pytest.mark.asyncio
async def test_chat_endpoint_options(settings: Settings) -> None:
    from function_app import chat

    mock_container = MagicMock()
    mock_container.settings = settings
    req = func.HttpRequest(method="OPTIONS", url="/api/chat", body=b"", headers={})
    with patch("function_app.get_container", return_value=mock_container):
        resp = await chat(req)
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_chat_endpoint_rate_limit(settings: Settings) -> None:
    from function_app import chat

    mock_container = MagicMock()
    mock_container.settings = settings
    mock_container.rate_limiter.allow.return_value = False
    req = func.HttpRequest(
        method="POST",
        url="/api/chat",
        body=b'{"question":"hi"}',
        headers={},
    )
    with patch("function_app.get_container", return_value=mock_container):
        resp = await chat(req)
    assert resp.status_code == 429


@pytest.mark.asyncio
async def test_chat_endpoint_bad_json(settings: Settings) -> None:
    from function_app import chat

    mock_container = MagicMock()
    mock_container.settings = settings
    mock_container.rate_limiter.allow.return_value = True
    req = func.HttpRequest(method="POST", url="/api/chat", body=b"{", headers={})
    with patch("function_app.get_container", return_value=mock_container):
        resp = await chat(req)
    assert resp.status_code == 400
