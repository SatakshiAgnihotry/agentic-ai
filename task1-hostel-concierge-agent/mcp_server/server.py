import os
from pathlib import Path

import jwt
from dotenv import load_dotenv
from mcp.server.fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations

from booking import change_stay, find_booking

load_dotenv(Path(__file__).resolve().parent.parent / ".env") # Load environment variables from .env file
SECRET = os.environ["HOSTEL_MCP_SECRET"]

mcp = FastMCP(
    "sunrise-hostel",
    host="127.0.0.1",
    port=8700,
    stateless_http=True,
    json_response=True,
)


def signed_in_guest(ctx: Context) -> dict:
    """Get the signed-in guest from the context."""
    headers = ctx.request_context.request.headers
    auth = headers.get("authorization", "")

    if not auth or not auth.startswith("Bearer "):
        raise ValueError("Not signed in: the app did not send a guest token")

    try:
        claims = jwt.decode(
            auth.removeprefix("Bearer "),
            SECRET,
            algorithms=["HS256"]
        )
    except jwt.PyJWTError:
        raise ValueError("Invalid or expired guest token")

    return {"guest_id": claims["sub"], "room": claims["room"]}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def get_booking(ctx: Context, room: str = "") -> dict:
    """Show the signed-in guest's own booking: name, room, check-in date, check-out date and status.
    Read-only, no approval needed. The app already knows who the guest is, so never ask for a
    guest ID. Pass `room` only if the guest names a specific room number.
    """

    # Extra credit: Guests can only view their own booking
    guest = signed_in_guest(ctx)

    if room and guest["room"] != room.strip():
        return {
            "outcome": "Not_authorized",
            "message": f"Guests can only view their own booking. Room {room.strip()} is not yours.",
        }

    booking = find_booking(guest["guest_id"])

    if booking is None:
        return {
            "outcome": "Not_found",
            "message": "No booking was found for this guest.",
        }

    if booking["room"] != guest["room"]:
        return {
            "outcome": "Not_authorized",
            "message": "This booking does not match your room.",
        }

    return {
        "outcome": "Success",
        "booking": {
            "name": booking["name"],
            "room": booking["room"],
            "check_in_date": booking["check_in_date"],
            "check_out_date": booking["check_out_date"],
            "status": booking["status"],
        },
    }


@mcp.tool(annotations=ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=True
))
def update_stay(
    ctx: Context,
    action: str,
    date: str,
    time: str
) -> dict:
    """Check the signed-in guest in or out of their own booking.
    This CHANGES the booking, so the app asks the guest to approve it before it runs.

    action: 'check_in' or 'check_out'. If the guest has not said which one, ask first.
    date: YYYY-MM-DD. Turn words like 'today' or 'tomorrow' into a real date.
    time: HH:MM in 24-hour format, for example 07:00. If the guest gives no time, use 11:00.
    Call get_booking first and do not propose an action the booking does not allow.
    """

    return _stay_change(ctx, action, date, time, dry_run=False)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def check_stay_change(ctx: Context, action: str, date: str, time: str) -> dict:
    """Internal: used by the app, not the model. Checks whether update_stay with these arguments
    would be allowed, without changing anything, so the guest is asked to approve only real actions.
    """
    return _stay_change(ctx, action, date, time, dry_run=True)


def _stay_change(ctx: Context, action: str, date: str, time: str, dry_run: bool) -> dict:
    guest = signed_in_guest(ctx)
    booking = find_booking(guest["guest_id"])

    if booking is not None and booking["room"] != guest["room"]:
        return {
            "outcome": "Not_authorized",
            "message": "This booking does not match your room.",
        }

    return change_stay(guest["guest_id"], action, date, time, dry_run=dry_run)


if __name__ == "__main__":
    print("Starting MCP server for Sunrise Hostel : http://127.0.0.1:8700/mcp")
    mcp.run(transport="streamable-http")