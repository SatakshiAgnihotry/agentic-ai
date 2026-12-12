"""Browser chat for the Sunshine Hostel Concierge."""

import streamlit as st
from config import DEFAULT_GUEST, DEMO_GUESTS, MAX_STEPS, MCP_URL,MODEL_NAME, TOOLS_NEEDING_APPROVAL
from concierge import Concierge, describe

SUGGESTIONS ={
    "R1 . My booking": "When is my checkout, and which room am I in?",
    "R2 . Check out": "Check me out tomorrow at 7 am.",
    "R3 . Room 204": "Show me the booking for room 204.",
    "R4 . Weather": "What's the weather today?",
}

STEP_EVENTS={ "tool_call","tool_result", "precheck_refused", "waiting", "approval", "skipped"}

st.set_page_config(page_title="Sunrise Hostel Concierge", page_icon="", layout="wide")

def start_chat(guest_id: str, max_steps: int)-> None:
    """start a new session: a fresh agent with empty memory for this guests"""
    st.session_state.agent = Concierge(DEMO_GUESTS[guest_id], max_steps=max_steps)
    st.session_state.chat=[]
    st.session_state.guest_id = guest_id

def add_reply(reply, max_steps: int)-> None:
    """show the agent's answer in chat, with the trace of how it got there."""
    st.session_state.chat.append(
        {"role": "assistant", "text": reply.text, "trace": reply.trace, "steps": reply.steps, "max_steps": max_steps}
    )

def show_trace(trace: list[dict], title: str)-> None:
    """show the loop's steps in box that opens on click"""
    steps =[event for event in trace if event["kind"] in STEP_EVENTS]
    if steps:
        with st.expander(title):
            for event in steps:
                st.markdown("- "+ describe(event))

def action_text(call: dict)-> str:
    args=call["args"]
    if call["name"] == "update_stay":
        action = {"check_in":"Check in", "check_out": "Check out"}.get(args.get("action"),args.get("action"))
        return f"{action} on {args.get('date')} at {args.get('time')}"
    return f"{call['name']}{args}"

with st.sidebar:
    st.header("Session")
    guest_id = st.selectbox(
        "Signed-in guest (demo)",
        list(DEMO_GUESTS),
        index=list(DEMO_GUESTS).index(DEFAULT_GUEST),
        format_func=lambda gid: f"{gid} · {DEMO_GUESTS[gid].name}",
    )
    max_steps = st.slider("Max tool steps per message", 1, 12, MAX_STEPS)

    # Start a session on first load, or a fresh one when the guest or step limit changes.
    if (
        "agent" not in st.session_state
        or st.session_state.get("guest_id") != guest_id
        or st.session_state.agent.max_steps != max_steps
    ):
        start_chat(guest_id, max_steps)

    agent = st.session_state.agent

    st.markdown(f"**Model:** `{MODEL_NAME}`")
    st.markdown(f"**MCP server:** `{MCP_URL}`")
    st.markdown("**Tools found on the server:**")
    for tool in agent.tools:
        if tool["name"] in TOOLS_NEEDING_APPROVAL:
            st.markdown(f"- 🔒 `{tool['name']}` needs your approval")
        else:
            st.markdown(f"- ✅ `{tool['name']}` is read-only, runs freely")

    st.markdown(f"**Memory:** {len(agent.messages)} messages in this session")

    if st.button("➕ New chat", use_container_width=True):
        start_chat(guest_id, max_steps)
        st.rerun()

    with st.expander("How this agent works"):
        st.markdown(
            """
            - **Loop:** the model picks a tool, the app runs it on the MCP server and sends back
              the result, until the model is done.
            - **Step limit:** after the set number of tool steps the loop stops with a message.\n
            - **Approval:** tools listed in `config.py` pause the loop until you click Approve or Reject.\n
            - **Context:** your guest ID and room travel in a signed token, never through the model.\n
            - **Memory:** the whole chat is sent to the model each time, so follow-up questions work.
            """
        )

# -------- Main page: the chat --------
st.title("Sunrise Hostel Concierge")
st.caption(
    f"Signed in as {agent.guest.name}, room {agent.guest.room}. Ask about your booking, check-in or checkout."
)

for message in st.session_state.chat:
    with st.chat_message(message["role"], avatar="🟡" if message["role"] == "user" else "🤖"):
        st.markdown(message["text"])
        if message["role"] == "assistant":
            show_trace(message["trace"], f"Agent trace · {message['steps']} of {message['max_steps']} tool steps")

prompt = None

if agent.pending:
    # Human approval: the loop is paused. Nothing changes until the guest clicks a button.
    call = agent.pending
    with st.chat_message("assistant", avatar="🤖"):
        st.warning("**Approval needed:** The agent wants to change your booking. Nothing happens until you decide.")
        st.markdown(f"**Proposed action:** `{call['name']}`")
        st.json({"tool": call["name"], "arguments": call["args"]})
        show_trace(agent.trace, "What the agent did so far")

        approve, reject = st.columns(2)
        decision = None

        if approve.button("✅ Approve", type="primary", use_container_width=True):
            decision = True

        if reject.button("❌ Reject", use_container_width=True):
            decision = False

        if decision is not None:
            with st.spinner("Working on it..."):
                reply = agent.decide(decision)
                if not reply.pending:
                    add_reply(reply, max_steps)
                st.rerun()

else:
    st.markdown("### Try the reference prompts:")
    for column, (label, text) in zip(st.columns(len(SUGGESTIONS)), SUGGESTIONS.items()):
        if column.button(label, use_container_width=True):
            prompt = text

typed = st.chat_input("Ask about your booking...", disabled=bool(agent.pending))
prompt = typed or prompt

if prompt:
    st.session_state.chat.append({"role": "user", "text": prompt})
    with st.chat_message("user", avatar="🟡"):
        st.markdown(prompt)

    with st.spinner("The concierge is working..."):
        reply = agent.send(prompt)
        if not reply.pending:
            add_reply(reply, max_steps)
        st.rerun()
