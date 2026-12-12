# Design note: Sunrise Hostel Concierge

## Why this is an agent and not a chatbot

A chatbot maps one message to one reply from what the model already knows. This concierge **decides
its own next action**. For each guest message the model chooses whether to call a tool, which tool and
with what arguments. It reads the result and then chooses again: another tool, a clarifying question,
or a final answer.

For R2 ("Check me out tomorrow at 7 am") the model plans two steps on its own: it reads the booking
with `get_booking`, then proposes `update_stay(check_out, <tomorrow's date>, 07:00)`. It acts on real state
(the booking file) through tools, and it adapts when a tool refuses, for example by explaining that a
guest who has not arrived cannot check out. Its working memory is the whole chat, so follow-ups like
"and what is my room again?" work.

## Where the loop runs

The loop is plain Python in `Concierge._run()` (`agent/concierge.py`), not inside the model or a
framework. Each pass:

1. Runs the tool calls the model queued, through the MCP client (`agent/mcp_tools.py`).
2. Sends the system prompt plus the full message history to Gemini.
3. If the answer has no tool calls, the turn ends with that text.
4. If the step count has reached `max_steps`, the requested calls are marked *skipped* and the
   turn ends with a clear step-limit message.
5. Otherwise it increments the step count, queues the new calls and goes back to 1.

The MCP server is a separate process. The agent reaches it only over streamable HTTP and shares no
Python code with it.

## How approval is enforced in code

`agent/config.py` declares `TOOLS_NEEDING_APPROVAL = {"update_stay"}`. In step 1, before running any
queued call, the loop checks this set. On a match it **does not call the tool**. It stores the call
as `pending`, and `_run()` returns to the UI with nothing changed. The only way forward is
`Concierge.decide(approved)`, which the UI calls from the Approve or Reject button. On Approve it runs
the stored call exactly as proposed; on Reject it feeds the model a "rejected, nothing changed"
result. While a call is pending, `send()` refuses new messages, so typing "yes, go ahead" cannot get
around the gate. The system prompt also mentions approval, but it is not what stops the action.

Before pausing, the loop runs a dry run: `APPROVAL_PRECHECKS` in `agent/config.py` maps `update_stay`
to the read-only `check_stay_change` tool, which applies the same booking rules without saving. If the
rules refuse the action (for example a guest who has not checked in asks to check out), the refusal goes
straight back to the model and no Approve / Reject is shown. Approval is asked only for actions that can
really happen. `update_stay` still checks the rules again when it runs after Approve.

## Context (extra credit)

The app holds the signed-in guest as a `GuestContext` (id, room). For every MCP call, `mcp_tools.py`
signs a 60-second JWT with these values. The server reads the guest only from that verified token;
the tools have no guest-id parameter. When the guest asks for room 204 (R3), the model can pass
`room="204"`, but the server compares it with the token's room 305 and returns `Not_authorized`.
