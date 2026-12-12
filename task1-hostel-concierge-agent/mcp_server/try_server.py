import asyncio
import os
import time
from pathlib import Path

import jwt
from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

load_dotenv(Path(__file__).resolve().parent.parent / ".env")  # Load environment variables from .env file
URL="http://127.0.0.1:8700/mcp"

def make_token(guest_id: str, room: str) -> str:
    """Create a JWT token for the guest."""
    claims={"sub": guest_id, "room": room, "exp": int(time.time()) + 60}  
    return jwt.encode(claims, os.environ["HOSTEL_MCP_SECRET"], algorithm="HS256")

async def main() -> None:
    """Main function to test the get_booking tool."""
    headers = {"Authorization": f"Bearer {make_token('G3', '305')}"}
    async with streamablehttp_client(URL, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Available tools:", [tool.name for tool in tools.tools])

            results = await session.call_tool("get_booking", {})
            print("Results:", results.content[0].text)

            results = await session.call_tool("get_booking", {"room": "204"})
            print("Results for room 204:", results.content[0].text)

asyncio.run(main())