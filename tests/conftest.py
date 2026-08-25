"""Shared pytest fixtures."""

from __future__ import annotations

import os
from typing import Any
from unittest.mock import MagicMock

import pytest
from azure.core.credentials import AccessToken

# Required before importing Settings-backed modules in some paths
os.environ.setdefault("CHAT_BACKEND", "fabric")
os.environ.setdefault("FABRIC_WORKSPACE_ID", "11111111-1111-1111-1111-111111111111")
os.environ.setdefault("FABRIC_DATA_AGENT_ID", "22222222-2222-2222-2222-222222222222")
os.environ.setdefault("RATE_LIMIT_REQUESTS_PER_MINUTE", "1000")
os.environ.setdefault("CHAT_MAX_QUESTION_LENGTH", "2000")
os.environ.setdefault("CHAT_MAX_RETRIES", "2")
os.environ.setdefault("CHAT_REQUEST_TIMEOUT_SECONDS", "5")

from src.api.dependencies import get_container
from src.config.settings import Settings, get_settings


@pytest.fixture(autouse=True)
def _clear_singletons() -> None:
    get_settings.cache_clear()
    get_container.cache_clear()
    yield
    get_settings.cache_clear()
    get_container.cache_clear()


@pytest.fixture
def settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture
def fake_token() -> AccessToken:
    return AccessToken(token="test-token", expires_on=9999999999)


@pytest.fixture
def mock_token_provider(fake_token: AccessToken) -> MagicMock:
    provider = MagicMock()
    provider.get_token.return_value = fake_token
    provider.get_bearer_token.return_value = fake_token.token
    return provider


@pytest.fixture
def sample_question() -> dict[str, Any]:
    return {"question": "Show me total sales last month"}
