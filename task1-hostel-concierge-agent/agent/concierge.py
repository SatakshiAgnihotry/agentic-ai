"""The concierge agent: a hand-written tool-calling loop with a step limit,
human approval enforced in code, and short-term memory for the session."""

import datetime
import json
from dataclasses import dataclass, field

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_google_genai import ChatGoogleGenerativeAI

from config import (
    APP_ONLY_TOOLS,
    APPROVAL_PRECHECKS,
    MAX_STEPS,
    MODEL_NAME,
    TOOLS_NEEDING_APPROVAL,
    TRACES_DIR,
    GuestContext,
)
from mcp_tools import call_tool, list_tools


SYSTEM_PROMPT = """You are the concierge of Sunrise Hostel. You help the signed-in guest with their own booking, check-in and checkout, and nothing else.

Today is {today} ({weekday}). Tomorrow is {tomorrow}. Use these to turn words like "today" or "tomorrow" into real dates.

How to work:
- The app already knows who the guest is. Never ask for a guest ID or a room number.
- To answer questions about the booking, call get_booking. If the guest asks about a specific room number, pass that number as room and let the system decide whether they may see it.
- To check in or check out, call get_booking first, then call update_stay. The app shows the guest an Approve / Reject choice, so do not ask for confirmation in your own words.
- When update_stay returns Success, the guest has already approved it and the change is done. Confirm it in the past tense (for example "You are checked out ...") and never ask them to approve again.
- If the guest wants to change their stay but does not say whether it is check-in or checkout, ask which one before calling any tool.
- If a tool returns an error other than success, explain it in plain words. Do not repeat the same call.
- If the guest rejects an action, tell them that nothing was changed.
- If a question is not about the guest's booking, check-in or checkout (for example weather, food or travel), politely say that you can only help with their booking.
- When you describe the booking, always give the room number, check-in date, check-out date and current status (booked, checked in or checked out).
- Keep answers short and friendly.
"""


def system_prompt() -> str:
    """The system prompt with today's date filled in."""
    today = datetime.date.today()
    tomorrow = today + datetime.timedelta(days=1)

    return SYSTEM_PROMPT.format(
        today=today.isoformat(),
        weekday=today.strftime("%A"),
        tomorrow=tomorrow.isoformat()
    )


@dataclass
class Reply:
    """What the agent hands back to the app after a guest message or an approval decision."""

    text: str = "" # the answer to show; empty while an action waits for approval
    pending: dict | None = None # the tool call waiting for the guest's Approve / Reject
    trace: list[dict] = field(default_factory=list) # everything that happened in this turn
    steps: int = 0 # tool iterations used in this turn


class Concierge:
    """One chat session for one signed-in guest."""

    def __init__(
        self,
        guest: GuestContext,
        max_steps: int = MAX_STEPS,
        model=None
    ):
        self.guest = guest
        self.max_steps = max_steps
        self.model_name = MODEL_NAME

        # discovered from the MCP server, not written here; the app's own check tools are hidden
        self.tools = [t for t in list_tools(guest) if t["name"] not in APP_ONLY_TOOLS]

        model = model or ChatGoogleGenerativeAI(
            model=MODEL_NAME,
            temperature=0
        )
        self.model = model.bind_tools(self.tools)

        self.messages = [] # short-term memory: the whole chat of this session
        self.queue = [] # tool calls from the model's last message that have not run yet
        self.pending = None # the tool call waiting for the guest's decision
        self.steps = 0 # tool iterations used for the current guest message
        self.trace = [] # what happened during the current guest message
        self.turn = 0

        started = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.trace_file = TRACES_DIR / f"{started}_{guest.guest_id}.md"

    def send(self, text: str) -> Reply:
        """Handle one message from the guest."""
        if self.pending:
            return Reply(
                text="Please approve or reject the pending action first.",
                pending=self.pending
            )

        self.turn += 1
        self.steps = 0
        self.trace = [{"kind": "guest", "text": text}]
        self.messages.append(HumanMessage(text))

        return self._run()

    def decide(self, approved: bool) -> Reply:
        """The guest approved or rejected the pending action. Act on it and continue the loop."""
        call, self.pending = self.pending, None

        if call is None:
            return Reply(text="There is no action waiting for approval.")

        if approved:
            self.trace.append({
                "kind": "approval",
                "tool": call["name"],
                "decision": "approved"
            })
            result = call_tool(
                self.guest,
                call["name"],
                call["args"]
            )
            result["approved_by_guest"] = True
        else:
            self.trace.append({
                "kind": "approval",
                "tool": call["name"],
                "decision": "rejected"
            })
            result = {
                "outcome": "Rejected",
                "message": "The guest rejected this action. Nothing was changed."
            }

        self._remember_result(call, result)

        return self._run()

    def _run(self) -> Reply:
        """The agent loop: run the requested tools, ask the model, repeat until there is an answer."""

        while True:

            # 1. Run the tools the model asked for, one at a time
            while self.queue:
                call = self.queue.pop(0)

                if call["name"] in TOOLS_NEEDING_APPROVAL and call["name"] in APPROVAL_PRECHECKS:
                    # Dry run first: do not ask the guest to approve an action the booking rules refuse.
                    check = call_tool(self.guest, APPROVAL_PRECHECKS[call["name"]], call["args"])
                    if check.get("outcome") != "Success":
                        self.trace.append({"kind": "precheck_refused", "tool": call["name"]})
                        self._remember_result(call, check)
                        continue

                if call["name"] in TOOLS_NEEDING_APPROVAL:
                    # Approval gate: pause here. Nothing runs until the app calls decide().
                    self.pending = call

                    self.trace.append({
                        "kind": "waiting",
                        "tool": call["name"],
                        "args": call["args"]
                    })

                    return Reply(
                        text="",
                        pending=self.pending,
                        trace=self.trace,
                        steps=self.steps
                    )

                self._remember_result(
                    call,
                    call_tool(self.guest, call["name"], call["args"])
                )

            # 2. Ask the model what to do next. It sees the whole chat so far (memory).
            try:
                answer = self.model.invoke(
                    [SystemMessage(system_prompt())] + self.messages
                )

            except Exception as error:
                return self._finish(
                    f"Sorry, I could not reach the language model: {str(error)[:200]}",
                    "error"
                )

            self.messages.append(answer)

            # 3. No tool calls means the model has its final answer
            if not answer.tool_calls:
                return self._finish(
                    answer.text or "Sorry, I have no answer for that. Could you rephrase it?",
                    "answer"
                )

            # 4. Step limit: never start more tool iterations than allowed
            if self.steps >= self.max_steps:
                for call in answer.tool_calls:
                    self.trace.append({
                        "kind": "skipped",
                        "tool": call["name"],
                        "args": call["args"]
                    })

                    self.messages.append(
                        ToolMessage(
                            content=json.dumps({
                                "outcome": "skipped",
                                "message": "Step limit reached."
                            }),
                            tool_call_id=call["id"],
                            name=call["name"],
                        )
                    )

                return self._finish(
                    f"I stopped after {self.max_steps} tool step(s) without finishing your request. "
                    "Please try again, or ask in a simpler way.",
                    "step_limit",
                )

            self.steps += 1

            for call in answer.tool_calls:
                self.trace.append({
                    "kind": "tool_call",
                    "step": self.steps,
                    "tool": call["name"],
                    "args": call["args"]
                })

            self.queue = list(answer.tool_calls)

    def _remember_result(self, call: dict, result: dict) -> None:
        """Put a tool result into memory so the model sees it on its next call."""

        self.messages.append(
            ToolMessage(
                content=json.dumps(result),
                tool_call_id=call["id"],
                name=call["name"]
            )
        )

        self.trace.append({
            "kind": "tool_result",
            "tool": call["name"],
            "result": result
        })

    def _finish(self, text: str, kind: str) -> Reply:
        """End the turn: remember the answer, save the trace and hand the reply to the app."""

        if kind != "answer":
            self.messages.append(AIMessage(text))

        self.trace.append({
            "kind": kind,
            "text": text
        })

        self._write_trace()

        return Reply(
            text=text,
            trace=self.trace,
            steps=self.steps
        )

    def _write_trace(self) -> None:
        TRACES_DIR.mkdir(exist_ok=True)
        new_file = not self.trace_file.exists()
        with open(self.trace_file, "a", encoding="utf-8") as f:
            if new_file:
                f.write(
                    f"# Trace: {self.guest.name} (guest {self.guest.guest_id}), room {self.guest.room}\n\n"
                    f"Model: {self.model_name}. Step limit: {self.max_steps}.\n\n"
                )

            f.write(f"\n## Turn {self.turn}\n\n")

            for event in self.trace:
                f.write(f"- {describe(event)}\n")

            f.write(f"\n- Tool steps used: {self.steps} (of {self.max_steps})\n\n")


def describe(event: dict) -> str:
    """One readable line for a trace event. The CLI, the UI and the trace files all use it."""
    kind = event["kind"]

    if kind == "guest":
        return f"Guest: **{event['text']}**"

    if kind == "tool_call":
        return f"Step {event['step']}: the model calls `{event['tool']}` with `{json.dumps(event['args'])}`"

    if kind == "tool_result":
        return f"Result from `{event['tool']}`: `{json.dumps(event['result'])}`"

    if kind == "waiting":
        return f"Paused: `{event['tool']}` needs the guest's approval before it can run"

    if kind == "precheck_refused":
        return f"Not sent for approval: the booking rules do not allow this `{event['tool']}`"

    if kind == "approval":
        return f"The guest **{event['decision']}** `{event['tool']}`"

    if kind == "skipped":
        return f"Not run because of the step limit: `{event['tool']}` with `{json.dumps(event['args'])}`"

    if kind == "step_limit":
        return f"Stopped by the step limit: **{event['text']}**"

    if kind == "error":
        return f"Error: `{event['text']}`"

    return f"Agent: {event['text']}"