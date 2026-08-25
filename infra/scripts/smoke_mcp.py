"""Smoke test: query published Fabric Data Agent via MCP."""
from __future__ import annotations

import asyncio
import os

from azure.identity import AzureCliCredential
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

WS = os.environ.get("FABRIC_WORKSPACE_ID", "7c3655e5-878e-4de6-ab4a-d90586dc3a05")
AGENT = os.environ.get("FABRIC_DATA_AGENT_ID", "613a6f43-c23c-43a3-a02a-b0cd0bc0afb6")
QUESTION = os.environ.get("SMOKE_QUESTION", "Show me total sales last month")


async def main() -> None:
    url = f"https://api.fabric.microsoft.com/v1/mcp/workspaces/{WS}/dataagents/{AGENT}/agent"
    cred = AzureCliCredential()
    headers = {"Authorization": f"Bearer {cred.get_token('https://api.fabric.microsoft.com/.default').token}"}
    async with streamablehttp_client(url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            tool = tools.tools[0]
            arg = next(iter(tool.inputSchema["properties"]))
            result = await session.call_tool(tool.name, {arg: QUESTION})
            print("\n".join(b.text for b in result.content if getattr(b, "text", None)))


if __name__ == "__main__":
    asyncio.run(main())
