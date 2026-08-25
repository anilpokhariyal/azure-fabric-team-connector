"""Eventhouse client unit tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.clients.eventhouse_client import EventhouseClient, question_to_kql
from src.config.settings import Settings
from src.models.errors import FabricAgentError


def _settings() -> Settings:
    return Settings(
        fabric_workspace_id="11111111-1111-1111-1111-111111111111",
        fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
        eventhouse_query_uri="https://trd-vn2fy8nz6cwhz9enh3.z9.kusto.fabric.microsoft.com",
        eventhouse_database="SalesEventhouse",
    )


def test_question_to_kql() -> None:
    assert "sum(amount)" in question_to_kql("What is the sum of amount across all sales?")
    assert "sum(amount)" in question_to_kql("what is the total sales we did?")
    assert question_to_kql("how many sales rows") == "sales | count"
    assert "by product" in question_to_kql("sales by product")


@pytest.mark.asyncio
async def test_ask_with_token_formats_total() -> None:
    client = EventhouseClient(_settings())
    with patch.object(client, "_execute", return_value=[[10460.0, 12]]):
        answer = await client.ask_with_token("total sales", "tok")
    assert "10,460" in answer


@pytest.mark.asyncio
async def test_ask_with_token_count() -> None:
    client = EventhouseClient(_settings())
    with patch.object(client, "_execute", return_value=[[12]]):
        answer = await client.ask_with_token("how many sales rows", "tok")
    assert "**12**" in answer


@pytest.mark.asyncio
async def test_ask_with_token_product_table() -> None:
    client = EventhouseClient(_settings())
    with patch.object(client, "_execute", return_value=[["Widget", 100.0, 2]]):
        answer = await client.ask_with_token("sales by product", "tok")
    assert "Widget" in answer


@pytest.mark.asyncio
async def test_ask_with_token_execute_error() -> None:
    client = EventhouseClient(_settings())
    with patch.object(client, "_execute", side_effect=RuntimeError("boom")), pytest.raises(
        FabricAgentError, match="Eventhouse query failed"
    ):
        await client.ask_with_token("total sales", "tok")


def test_execute_calls_kusto() -> None:
    client = EventhouseClient(_settings())
    fake_table = MagicMock()
    fake_table.__iter__ = lambda self: iter([[1, 2]])
    fake_result = MagicMock()
    fake_result.primary_results = [fake_table]
    fake_client = MagicMock()
    fake_client.execute.return_value = fake_result
    with (
        patch("azure.kusto.data.KustoConnectionStringBuilder") as kcsb,
        patch("azure.kusto.data.KustoClient", return_value=fake_client) as kc,
    ):
        kcsb.with_aad_user_token_authentication.return_value = "conn"
        rows = client._execute("tok", "sales | count")
    assert rows == [[1, 2]]
    fake_client.execute.assert_called_once()
    fake_client.close.assert_called_once()


@pytest.mark.asyncio
async def test_ask_requires_token() -> None:
    client = EventhouseClient(_settings())
    with pytest.raises(FabricAgentError, match="bearer"):
        await client.ask("hi")


def test_requires_settings() -> None:
    with pytest.raises(FabricAgentError):
        EventhouseClient(
            Settings(
                fabric_workspace_id="11111111-1111-1111-1111-111111111111",
                fabric_data_agent_id="22222222-2222-2222-2222-222222222222",
                eventhouse_query_uri="",
                eventhouse_database="",
            )
        )
