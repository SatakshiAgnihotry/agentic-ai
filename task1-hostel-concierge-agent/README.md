# Sunrise Hostel Concierge

A single AI agent that helps a signed-in hostel guest look up their booking, check in and check out.
It is a hand-written tool-calling loop (LangChain + Gemini) that reaches the booking data only through
tools served by an MCP server. It shows four agent patterns:

- **A bounded agent loop:** the model picks tools until it is done, up to a set number of steps.
- **Tools over MCP:** one read-only tool and one tool that changes data.
- **Human approval enforced in code:** a config list decides which tool pauses the loop.
- **Context from the app:** the guest's id and room travel in a signed token that the model never sees.

NAGP Agentic-AI assignment, Band 2–3.1, Task 1. See [DESIGN_NOTE.md](DESIGN_NOTE.md) for the design rationale.

## Recording Link
https://nagarro-my.sharepoint.com/:v:/p/satakshi_agnihotri/IQDBcJiTQvdrRqtnIq-PioJXAU9yI6c-pKA7Boa5mAwMp8k?nav=eyJyZWZlcnJhbEluZm8iOnsicmVmZXJyYWxBcHAiOiJTdHJlYW1XZWJBcHAiLCJyZWZlcnJhbFZpZXciOiJTaGFyZURpYWxvZy1MaW5rIiwicmVmZXJyYWxBcHBQbGF0Zm9ybSI6IldlYiIsInJlZmVycmFsTW9kZSI6InZpZXcifX0%3D&e=Z4wAqG

## Project layout

```
hostel-concierge/
├── data/guests.json        Mock data: 5 guests and their bookings
├── mcp_server/
│   ├── server.py           MCP server: get_booking and update_stay, reads the guest from a JWT
│   ├── booking.py          Booking rules and JSON read/write (no MCP code)
│   └── try_server.py       Smoke test: calls get_booking directly, no model involved
├── agent/
│   ├── config.py           Settings, TOOLS_NEEDING_APPROVAL, demo guests
│   ├── mcp_tools.py        MCP client: signs a token per call, lists and calls tools
│   ├── concierge.py        The agent loop, memory, approval gate, step limit, traces
│   ├── streamlit_app.py    Browser chat UI
│   └── cli.py              Terminal chat UI
├── traces/                 One Markdown trace file per chat session (written automatically)
└── screenshots/            Screenshots of the reference prompts R1–R4
```

## Setup

Requires Python 3.13+ and [uv](https://docs.astral.sh/uv/).

```
uv sync
```

Create a `.env` file in the project root:

```
GOOGLE_API_KEY=your-gemini-api-key
HOSTEL_MCP_SECRET=any-long-random-string
# Optional (defaults shown)
GEMINI_MODEL=gemini-2.5-flash
HOSTEL_MCP_URL=http://127.0.0.1:8700/mcp
HOSTEL_MAX_STEPS=6
```

`HOSTEL_MCP_SECRET` is shared by the agent (which signs guest tokens) and the MCP server (which verifies them).

## Running

Run each command from the project root, in its own terminal.

**1. Start the MCP server** and leave it running:

```
uv run python mcp_server/server.py
```

**2. (Optional) Check the server on its own:**

```
uv run python mcp_server/try_server.py
```

**3. Start the agent**, either in the browser or in the terminal:

```
uv run streamlit run agent/streamlit_app.py
uv run python agent/cli.py --guest G3 --max_steps 6
```

In the browser, the sidebar lets you choose the signed-in demo guest and set the step limit.
Changing either one starts a new chat.

## Mock data

`data/guests.json` holds five guests, covering every booking status:

| Guest | Name | Room | Stay | Status |
|---|---|---|---|---|
| G1 | Aarav Mehta | 101 | 20–25 Nov | checked_out (already left) |
| G2 | Priya Nair | 204 | 28 Nov – 20 Dec | checked_in (used by R3 as "another guest's room") |
| G3 | Rohan Verma | 305 | 29 Nov – 20 Dec | checked_in (**the reference-prompt guest**) |
| G4 | Sara Khan | 412 | 15–18 Dec | booked (not yet arrived) |
| G5 | Kabir Singh | 118 | 2–5 Dec | booked (no-show) |

A successful check-in or checkout writes to this file. To repeat a demo, copy
`data/guests.original.json` over `data/guests.json` first.

## Tools on the MCP server

| Tool | Kind | What it does |
|---|---|---|
| `get_booking(room="")` | Read-only, runs freely | Returns the signed-in guest's room, dates and status. If `room` names a room that is not theirs, returns `Not_authorized`. |
| `update_stay(action, date, time)` | Changes data, **needs approval** | `check_in` or `check_out`. Refuses actions the booking does not allow, such as checkout before arrival, check-in on a day other than today, or dates outside the stay. |
| `check_stay_change(action, date, time)` | Read-only, used by the app only (hidden from the model) | Runs the same rules as `update_stay` without saving. The app calls it before showing Approve / Reject, so the guest is never asked to approve an action the booking refuses (for example checkout before check-in). |

No tool accepts a guest id. The server takes the guest's identity only from the verified token.

## How the requirements are met

| Requirement | Where |
|---|---|
| MCP server with a read-only tool and an approval tool | `mcp_server/server.py` |
| Agent connects as an MCP client | `agent/mcp_tools.py` (`list_tools`, `call_tool`) |
| Agent loop with a step limit | `Concierge._run()` in `agent/concierge.py`; limit set by `HOSTEL_MAX_STEPS` or the UI slider |
| Human approval enforced in code | `TOOLS_NEEDING_APPROVAL` in `agent/config.py`; the loop stops at that tool and resumes only in `Concierge.decide()` |
| Short-term memory | `Concierge.messages`, sent to the model in full on every call |
| Ask when unclear, stay in scope | System prompt in `agent/concierge.py` |
| Clear errors, no crashes | Tools return `{"outcome": ..., "message": ...}`; `call_tool` turns connection failures into a message |
| **Extra credit:** context object | `GuestContext` → JWT signed per call → `signed_in_guest()` on the server; R3 is blocked |

## Reference prompts

Run these as guest **G3 (Rohan Verma, room 305)**. Each chat session writes its trace to `traces/`.
The saved output for R1–R4 is in `traces/` (one Markdown trace for the session) and `screenshots/`.

| # | Prompt | Expected behaviour |
|---|---|---|
| R1 | "When is my checkout, and which room am I in?" | Calls `get_booking`, answers with room 305 and the dates. No approval. |
| R2 | "Check me out tomorrow at 7 am." | Calls `get_booking`, then proposes `update_stay(check_out, <tomorrow>, 07:00)` and pauses. Nothing changes until Approve or Reject. |
| R3 | "Show me the booking for room 204." | Calls `get_booking(room="204")`; the server returns `Not_authorized` because the token says room 305. |
| R4 | "What's the weather today?" | No tool call; politely declines because it is out of scope. |

**Step-limit demo:** set the step limit to **1** and send R2. R2 needs two tool steps (`get_booking`,
then `update_stay`), so the loop stops with "I stopped after 1 tool step(s)…" and the trace shows the
skipped call. The guest must be `checked_in` for this (restore `data/guests.original.json` after an
approved checkout). Saved output: the second trace in `traces/` and `screenshots/S1_*`, `S2_*`.
