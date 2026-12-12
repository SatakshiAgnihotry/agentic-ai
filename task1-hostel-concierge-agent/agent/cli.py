import argparse

from config import DEFAULT_GUEST, DEMO_GUESTS, MAX_STEPS
from concierge import Concierge, describe

STEP_EVENTS={ "tool_call","tool_result", "precheck_refused", "waiting", "approval", "skipped"}

def plain(line: str) -> str:
    return line.replace("**", "").replace("`", "")

def main() -> None:
    parser = argparse.ArgumentParser(description="Sunrise Hostel Concierge CLI")
    parser.add_argument("--guest", default=DEFAULT_GUEST, choices=list(DEMO_GUESTS), help="demo sign-in")
    parser.add_argument("--max_steps", type=int, default=MAX_STEPS, help="tool steps allowed per message")
    args = parser.parse_args()

    guest = DEMO_GUESTS[args.guest]
    try:
        agent = Concierge(guest, max_steps=args.max_steps)
    except Exception as error:
        print(f"Could not start the agent: {error}")
        return

    print(f"Sunrise Hostel concierge | signed in as {guest.name} (room {guest.room})!")
    print(f"Model: {agent.model_name} | Max steps per message: {args.max_steps} | tools:{', '.join(t['name'] for t in agent.tools)}")
    print("Type 'exit' to quit.")

    while True:
        text = input("\nYou: ").strip()
        if text.lower() in {"exit", "quit"}:
            break
        if not text:
            continue    

        reply =agent.send(text)
        shown=0
        while True:
            for event in reply.trace[shown:]:
                if event["kind"] in STEP_EVENTS:
                    print(" >",plain(describe(event)))
            shown=len(reply.trace)
            if  not reply.pending:
                break
            call=reply.pending
            print(f"\nApproval needed: {call['name']} {call['args']}")
            choice=input("Approve? (y/n): ").strip().lower()
            reply=agent.decide(choice in {"y","yes"})

        print(f"\nAgent: {reply.text}")
        print(f"Tool steps used: {reply.steps} of {args.max_steps}")

if __name__ == "__main__":
    main()