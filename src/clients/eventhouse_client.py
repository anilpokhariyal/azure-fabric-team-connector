"""Query Fabric Eventhouse (KQL) with a user token.

Fabric Data Agent MCP returns 403 for third-party app user tokens.
Eventhouse accepts a cluster-scoped user token and returns real sales facts.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Protocol

from src.config.settings import Settings
from src.models.errors import FabricAgentError

logger = logging.getLogger(__name__)


class AgentClientProtocol(Protocol):
    async def ask(self, question: str) -> str: ...


def question_to_kql(question: str) -> str:
    """Minimal NL → KQL for the sales demo table."""
    q = question.lower()
    if re.search(r"\b(sum|total|amount)\b", q) and re.search(r"\b(sale|sales|amount)\b", q):
        return "sales | summarize total=sum(amount), rows=count()"
    if re.search(r"\b(count|how many)\b", q) and re.search(r"\b(sale|sales|row)\b", q):
        return "sales | count"
    if re.search(r"\bby\s+product\b", q) or "product" in q:
        return "sales | summarize total=sum(amount), rows=count() by product | order by total desc"
    # Default: overall total (covers “what is the total sales we did?”)
    return "sales | summarize total=sum(amount), rows=count()"


class EventhouseClient:
    """Runs KQL against SalesEventhouse as the signed-in user."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        if not (settings.eventhouse_query_uri and settings.eventhouse_database):
            raise FabricAgentError(
                "EVENTHOUSE_QUERY_URI and EVENTHOUSE_DATABASE are required for Teams",
                retryable=False,
            )

    async def ask(self, question: str) -> str:
        raise FabricAgentError(
            "Eventhouse requires a user bearer token (Teams sign-in)",
            retryable=False,
        )

    async def ask_with_token(self, question: str, bearer_token: str) -> str:
        kql = question_to_kql(question)
        logger.info("Eventhouse KQL=%s", kql)
        try:
            rows = await asyncio.to_thread(self._execute, bearer_token, kql)
        except FabricAgentError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("Eventhouse query failed")
            raise FabricAgentError(f"Eventhouse query failed: {exc}", retryable=False) from exc
        return _format_rows(kql, rows)

    def _execute(self, bearer_token: str, kql: str) -> list[list]:
        from azure.kusto.data import KustoClient, KustoConnectionStringBuilder

        uri = self._settings.eventhouse_query_uri.rstrip("/")
        kcsb = KustoConnectionStringBuilder.with_aad_user_token_authentication(uri, bearer_token)
        client = KustoClient(kcsb)
        try:
            result = client.execute(self._settings.eventhouse_database, kql)
            table = result.primary_results[0]
            return [list(row) for row in table]
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()


def _format_rows(kql: str, rows: list[list]) -> str:
    if not rows:
        return "No rows returned from Eventhouse."
    # sum/total shape: [[10460.0, 12]]
    if "summarize total=sum(amount)" in kql and "by product" not in kql and rows and len(rows[0]) >= 1:
        total = rows[0][0]
        extra = f" across {int(rows[0][1])} rows" if len(rows[0]) > 1 else ""
        # format 10460.0 → 10,460
        try:
            num = float(total)
            text = f"{num:,.0f}" if num == int(num) else f"{num:,.2f}"
        except (TypeError, ValueError):
            text = str(total)
        return f"The sum of amount across all sales is **{text}**{extra}."
    if "count" in kql and rows and len(rows[0]) >= 1:
        return f"There are **{rows[0][0]}** sales rows."
    lines = [f"`{kql}`", ""]
    for row in rows[:25]:
        lines.append("- " + ", ".join(str(c) for c in row))
    return "\n".join(lines)
