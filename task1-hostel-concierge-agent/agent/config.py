import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env")  # Load environment variables from .env file

MCP_URL= os.getenv("HOSTEL_MCP_URL", "http://127.0.0.1:8700/mcp")
MCP_SECRET= os.environ["HOSTEL_MCP_SECRET"]

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
MAX_STEPS = int(os.getenv("HOSTEL_MAX_STEPS", "6"))

TOOLS_NEEDING_APPROVAL = {"update_stay"}

# Before asking for approval, the app runs this read-only check with the same arguments.
# If the booking rules refuse the action, the guest is not asked to approve it.
APPROVAL_PRECHECKS = {"update_stay": "check_stay_change"}

# Tools the app uses itself; they are not offered to the model.
APP_ONLY_TOOLS = set(APPROVAL_PRECHECKS.values())

TRACES_DIR = PROJECT_DIR / "traces"

@dataclass(frozen=True)
class GuestContext:
    guest_id: str
    room: str
    name: str

DEMO_GUESTS = {
    "G2": GuestContext(guest_id="G2", room="204", name="Priya Nair"),
    "G3": GuestContext(guest_id="G3", room="305", name="Rohan Verma"),
    "G4": GuestContext(guest_id="G4", room="412", name="Sara Khan"),
    "G5": GuestContext(guest_id="G5", room="118", name="Kabir Singh"),
    "G1": GuestContext(guest_id="G1", room="101", name="Aarav Mehta"), 
}
DEFAULT_GUEST = "G3"   