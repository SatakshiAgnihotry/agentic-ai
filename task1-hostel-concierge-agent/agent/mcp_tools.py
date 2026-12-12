"""MCP client: the agent's only way to reach the booking's tools."""

import asyncio
import json
import time
from contextlib import asynccontextmanager

import jwt
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from config import MCP_URL, MCP_SECRET, GuestContext

def make_token(guest: GuestContext) -> str:
    """Sign the guest's identity so the server can verify it. The token expires in 60 seconds."""
    claims = {"sub": guest.guest_id, "room": guest.room, "exp": int(time.time()) + 60}
    return jwt.encode(claims, MCP_SECRET, algorithm="HS256")

@asynccontextmanager
async def open_session(guests: GuestContext):
    """Open a session with the MCP server with fresh token for the given guest."""
    headers = {"Authorization": f"Bearer {make_token(guests)}"}
    async with streamablehttp_client(MCP_URL, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session

async def _list_tool(guest: GuestContext) -> list:
    async with open_session(guest) as session:
        results = await session.list_tools()
        return results.tools

async def _call_tool(guest: GuestContext, name: str, arguments: dict) -> dict:
    async with open_session(guest) as session:
        results = await session.call_tool(name, arguments)
    text = results.content[0].text if results.content else ""
    if results.isError:
        return {"outcome": "Error", "message": text}
    return json.loads(text)

def list_tools(guest: GuestContext) -> list[dict]:
    """Ask the mcp server which tools it offers, in format the modal needs."""
    try:
        tools = asyncio.run(_list_tool(guest))
    except Exception as error:
        raise ConnectionError(f"Could not connect to the MCP server: {error}") from error
    return [{"name": tool.name, "description": tool.description, "parameters": tool.inputSchema} for tool in tools]

def call_tool(guest: GuestContext, name: str, arguments: dict) -> dict:
    """run one tool on mcp server as this guest. It never crashes: problems come back as result."""
    try:
        return asyncio.run(_call_tool(guest, name, arguments))
    except Exception:
        return {"outcome": "Error", "message": "Booking server cannot be reached. Please try later."}