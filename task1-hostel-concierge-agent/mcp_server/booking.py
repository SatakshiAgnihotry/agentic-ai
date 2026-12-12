import datetime
import json
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "guests.json"


def load_guests() -> list[dict]:
    """Load the guest data from the JSON file."""
    if not DATA_FILE.exists():
        return []

    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_guests(guests: list[dict]) -> None:
    """Save all guests back to the JSON file."""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(guests, f, indent=2)


def find_booking(guest_id: str) -> dict | None:
    """Find a booking by guest ID."""
    guests = load_guests()

    for guest in guests:
        if guest.get("guest_id") == guest_id:
            return guest

    return None


def change_stay(guest_id: str, action: str, date: str, time: str, dry_run: bool = False) -> dict:
    """Check the guest in or out, but only if the booking rules allow it.
    With dry_run=True only the rules are checked and nothing is saved."""

    # 1. Request sahi hai ya nahi
    if action not in ("check_in", "check_out"):
        return {
            "outcome": "Invalid_request",
            "message": "Action must be 'check_in' or 'check_out'."
        }

    try:
        day = datetime.date.fromisoformat(date)
        datetime.datetime.strptime(time, "%H:%M")
    except ValueError:
        return {
            "outcome": "Invalid_request",
            "message": "Use the date as YYYY-MM-DD and the time as HH:MM (24-hour)."
        }

    today = datetime.date.today()

    if day < today:
        return {
            "outcome": "Invalid_request",
            "message": "The date cannot be in the past."
        }

    # 2. Guest ki booking dhoondo (wahi list jo baad me save hogi)
    guests = load_guests()
    booking = None

    for guest in guests:
        if guest.get("guest_id") == guest_id:
            booking = guest
            break

    if booking is None:
        return {
            "outcome": "Not_found",
            "message": "No booking was found for this guest."
        }

    check_in_day = datetime.date.fromisoformat(booking["check_in_date"])
    check_out_day = datetime.date.fromisoformat(booking["check_out_date"])
    status = booking["status"]

    # 3. Booking ke rules
    if status == "checked_out":
        return {
            "outcome": "Not_allowed",
            "message": "This stay is already checked out."
        }

    if action == "check_in":
        if status == "checked_in":
            return {
                "outcome": "Not_allowed",
                "message": "You are already checked in."
            }

        if day != today:
            return {
                "outcome": "Not_allowed",
                "message": "Check-in can only be done for today."
            }

        if today < check_in_day:
            return {
                "outcome": "Not_allowed",
                "message": f"Your booking starts on {check_in_day}. Check-in is not possible before that."
            }

        if today > check_out_day:
            return {
                "outcome": "Not_allowed",
                "message": f"Your booking ended on {check_out_day}."
            }

        if dry_run:
            return {"outcome": "Success", "message": "Check-in is allowed."}

        booking["status"] = "checked_in"
        booking["checked_in_at"] = f"{date} {time}"

        message = f"Checked in to room {booking['room']} on {date} at {time}."

    else:
        if status == "booked":
            return {
                "outcome": "Not_allowed",
                "message": "You have not checked in yet, so checkout is not possible."
            }

        if day > check_out_day:
            return {
                "outcome": "Not_allowed",
                "message": f"Your booking ends on {check_out_day}. Checkout after that date is not possible."
            }

        if dry_run:
            return {"outcome": "Success", "message": "Checkout is allowed."}

        booking["status"] = "checked_out"
        booking["check_out_date"] = date  # the stay now ends on the day the guest actually left
        booking["checked_out_date"] = date
        booking["checked_out_at"] = f"{date} {time}"

        message = f"Checked out from room {booking['room']} on {date} at {time}."

    # 4. Badlav file me save karo
    save_guests(guests)

    return {
        "outcome": "Success",
        "message": message,
        "status": booking["status"]
    }