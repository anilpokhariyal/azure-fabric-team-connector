"""Unit tests for validation and models."""

from __future__ import annotations

import json

import pytest

from src.config.settings import Settings
from src.models.errors import ValidationError
from src.utils.validation import parse_chat_body


def test_parse_valid_body(settings: Settings) -> None:
    req = parse_chat_body(json.dumps({"question": "  hello  "}), settings)
    assert req.question == "hello"


def test_parse_empty_body(settings: Settings) -> None:
    with pytest.raises(ValidationError, match="required"):
        parse_chat_body(None, settings)


def test_parse_invalid_json(settings: Settings) -> None:
    with pytest.raises(ValidationError, match="Invalid JSON"):
        parse_chat_body(b"{not-json", settings)


def test_parse_whitespace_question(settings: Settings) -> None:
    with pytest.raises(ValidationError):
        parse_chat_body(json.dumps({"question": "   "}), settings)


def test_parse_too_long(settings: Settings) -> None:
    long_q = "x" * (settings.chat_max_question_length + 1)
    with pytest.raises(ValidationError, match="max length"):
        parse_chat_body(json.dumps({"question": long_q}), settings)


def test_parse_non_object(settings: Settings) -> None:
    with pytest.raises(ValidationError, match="object"):
        parse_chat_body(json.dumps(["nope"]), settings)


def test_settings_mcp_url(settings: Settings) -> None:
    assert "/v1/mcp/workspaces/" in settings.fabric_mcp_url
    assert settings.fabric_data_agent_id in settings.fabric_mcp_url
