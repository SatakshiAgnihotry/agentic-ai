# Agentic AI

The repository has two tasks. Each lives in its own folder with its own README and setup steps.

| Task | Folder | What it is | Stack |
|---|---|---|---|
| 1 | [task1-hostel-concierge-agent](task1-hostel-concierge-agent) | **Sunrise Hostel Concierge.** A single AI agent that helps a signed-in guest look up their booking, check in and check out. | Python, LangChain, Gemini, MCP, Streamlit |
| 2 | [task2-incident-response-n8n](task2-incident-response-n8n) | **ShopNow Smart Incident Response Agent.** An n8n workflow that tells a front-desk agent which team should handle a production incident and what to do first. | n8n, Gemini, Google Sheets |

## Github Link

https://github.com/SatakshiAgnihotry/agentic-ai

## Recording Link

https://nagarro-my.sharepoint.com/:v:/p/satakshi_agnihotri/IQDBcJiTQvdrRqtnIq-PioJXAU9yI6c-pKA7Boa5mAwMp8k?nav=eyJyZWZlcnJhbEluZm8iOnsicmVmZXJyYWxBcHAiOiJTdHJlYW1XZWJBcHAiLCJyZWZlcnJhbFZpZXciOiJTaGFyZURpYWxvZy1MaW5rIiwicmVmZXJyYWxBcHBQbGF0Zm9ybSI6IldlYiIsInJlZmVycmFsTW9kZSI6InZpZXcifX0%3D&e=Z4wAqG

## Task 1: Hostel Concierge Agent

A hand-written tool-calling loop that reaches booking data only through tools served by an MCP server. It shows four agent patterns:

- **A bounded agent loop:** the model picks tools until it is done, up to a set number of steps.
- **Tools over MCP:** one read-only tool and one tool that changes data.
- **Human approval enforced in code:** a config list decides which tool pauses the loop.
- **Context from the app:** the guest's id and room travel in a signed token that the model never sees.

Quick start (details in the [task README](task1-hostel-concierge-agent/README.md)):

```
uv sync
uv run python mcp_server/server.py          # terminal 1
uv run streamlit run agent/streamlit_app.py # terminal 2
```

Also see the [design note](task1-hostel-concierge-agent/DESIGN_NOTE.md), the saved `traces/` and the `screenshots/`.

## Task 2: Incident Response Agent (n8n)

The front desk types what they know in plain language. The workflow masks personal and secret details, works out severity and urgency, and asks an AI agent to pick a team from a Google Sheets Team Directory. It then validates the agent's answer and returns a short summary.

```
Manual Trigger → Incident Input → Redact Sensitive Text → Enrich Context → Incident Routing Agent
              → Read Team Directory → Validate Decision → Final Output
```

Quick start (details in the [task README](task2-incident-response-n8n/README.md)):

1. Import `team_directory.csv` into a Google Sheet tab named **Team Directory**.
2. Import `workflow.json` into n8n.
3. Add your Gemini and Google Sheets credentials, then run the workflow.

## Repository layout

```
.
├── task1-hostel-concierge-agent/
│   ├── agent/            Agent loop, MCP client, Streamlit and CLI front ends
│   ├── mcp_server/       MCP server with the booking tools
│   ├── data/             Mock guest data
│   ├── traces/           Saved session traces
│   ├── screenshots/      Reference prompt screenshots
│   └── README.md
└── task2-incident-response-n8n/
    ├── workflow.json         n8n workflow export
    ├── team_directory.csv    Team Directory data for Google Sheets
    └── README.md
```

## Requirements

- Task 1: Python 3.13+, [uv](https://docs.astral.sh/uv/), a Gemini API key.
- Task 2: an n8n instance (Cloud or self-hosted), a Gemini API key, a Google account for Sheets.

API keys and `.env` files are not committed. Create your own as described in each task's README.
