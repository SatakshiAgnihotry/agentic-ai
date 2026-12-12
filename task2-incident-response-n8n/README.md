# ShopNow Smart Incident Response Agent (n8n)

An agent-style n8n workflow that tells a non-technical front-desk support agent **which team should handle a
production incident, and what to do first**. The front desk types what they know in plain language. The workflow
masks personal and secret details, works out severity and urgency, and asks an AI agent to pick a team from a
Google Sheets Team Directory. It then checks the agent's answer and returns a short summary.

## Github Link

https://github.com/SatakshiAgnihotry/agentic-ai

## Recording Link

https://nagarro-my.sharepoint.com/:v:/p/satakshi_agnihotri/IQDBcJiTQvdrRqtnIq-PioJXAU9yI6c-pKA7Boa5mAwMp8k?nav=eyJyZWZlcnJhbEluZm8iOnsicmVmZXJyYWxBcHAiOiJTdHJlYW1XZWJBcHAiLCJyZWZlcnJhbFZpZXciOiJTaGFyZURpYWxvZy1MaW5rIiwicmVmZXJyYWxBcHBQbGF0Zm9ybSI6IldlYiIsInJlZmVycmFsTW9kZSI6InZpZXcifX0%3D&e=Z4wAqG


## Files

| File | What it is |
|---|---|
| `workflow.json` | The n8n workflow export (deliverable). Import it into n8n. |
| `team_directory.csv` | Data for the **Team Directory** tab of the Google Sheet (7 fictional teams). |

## Workflow

```
Manual Trigger → Incident Input → Redact Sensitive Text → Enrich Context → Incident Routing Agent → Read Team Directory → Validate Decision → Final Output
                                                                                  │        │
                                                                Google Gemini Chat Model   Team Directory (Google Sheets tool)
```

| # | Node | Type | What it does |
|---|---|---|---|
| 1 | Manual Trigger | Manual Trigger | Starts the run. |
| 2 | Incident Input | Set | The front desk's report: `error_summary`, `specific_error`, `users_affected`, `minutes_since_start`. |
| 3 | Redact Sensitive Text | Code | **Guardrail.** Masks emails, phone numbers, long numbers (cards, accounts) and token-like strings (API keys) before anything reaches the agent. |
| 4 | Enrich Context | Code | Derives `severity_hint` and `urgency` (thresholds below). |
| 5 | Incident Routing Agent | AI Agent | Calls the Team Directory tool, picks the team, the first action and a message for the team, and replies in JSON. |
| 5a | Google Gemini Chat Model | LLM | `gemini-2.5-flash`, temperature 0.2. |
| 5b | Team Directory | Google Sheets tool | Reads the Team Directory tab. Its description tells the agent when and why to call it. |
| 6 | Read Team Directory | Google Sheets | Reads the same tab again so that validation can check the agent's answer against it. |
| 7 | Validate Decision | Code | Checks the team, contacts, action and tone, and corrects anything that fails (below). |
| 8 | Final Output | Code | Returns short, labelled plain-language fields (severity, team, contact, channel, first action, message) that a front-desk agent can read in under 30 seconds. |

## Setup (n8n Cloud)

1. **Google Sheet.** Create a sheet named **ShopNow Support Data**. Rename the first tab to exactly
   **Team Directory**. Use *File → Import → Upload* with `team_directory.csv`, and choose *Replace current sheet*.
2. **Import the workflow.** In n8n: *Workflows → Create → ⋯ → Import from File → `workflow.json`*.
3. **Gemini credential.** Open **Google Gemini Chat Model** → *Credential → Create new* → paste a Gemini API key
   (from Google AI Studio).
4. **Google Sheets credential.** Open **Team Directory** (the tool under the agent) → *Credential → Create new →
   Sign in with Google*. In **Document**, replace the sheet URL with the URL of your own copy of the Team
   Directory sheet (step 1). Do the same in **Read Team Directory**, using the same credential.
5. Click **Execute workflow**, then open **Final Output** and switch the output to *Schema* or *Table* view.

To try another incident, edit the four fields in **Incident Input** and run again.

## Thresholds (Enrich Context)

**Customers affected.** The front desk writes this in plain language, so the node reads it:
`"around 800"` → 800, `"1.5k"` → 1500, `"everyone"` / `"thousands"` → 1000, `"many"` / `"hundreds"` → 200,
`"a few"` / `"some"` → 10.

**severity_hint**

| Customers affected | Severity |
|---|---|
| fewer than 50 | low |
| 50 to 499 | medium |
| 500 or more | high |

It is then **raised one level** if the report is about payments, checkout, refunds, login, the whole site or app
being down, or a 5xx server error. These hit revenue or block every customer, so even a small number of reports
matters.

**urgency** (minutes since the first report)

| Minutes | Urgency | Why |
|---|---|---|
| under 15 | new | It may still be a blip; reports are still coming in. |
| 15 to 60 | ongoing | It is clearly not a blip; the team should be working on it. |
| over 60 | prolonged | Customers have been affected for over an hour; it needs pressure. |

## Guardrails and validation

**Before the agent (Redact Sensitive Text).** Emails become `[EMAIL REDACTED]`. Runs of 10–12 digits become
`[PHONE REDACTED]`, and runs of 13 or more become `[NUMBER REDACTED]`. Strings of 20+ characters that mix letters
and digits become `[TOKEN REDACTED]`. Short numbers such as counts, times and error codes (502) are kept, because
the agent needs them. Only the redacted fields are passed to the agent.

**After the agent (Validate Decision).** This step uses simple, explainable logic:

| Check | Rule | If it fails |
|---|---|---|
| Team is real | `primary_team` must match a row in the Team Directory | Falls back to Platform and infrastructure, with a note. |
| Contacts are real | On-call contact and channel must equal the sheet's values | Always replaced with the sheet's values, so no invented contacts. |
| Action fits severity | **high** must say to act now (now / urgently / at once / call / escalate / immediately). **low** must not page anyone or open a war room. | The standard action for that severity is shown instead. |
| Tone fits urgency | **prolonged** must sound pressing (urgent / still / for over…). **new** low or medium incidents must not shout (`!!`, ALL CAPS). | The standard message for that urgency is shown instead. |

Every check, and anything corrected, is listed at the bottom of the summary.

## Test inputs

Paste these into **Incident Input**, one set at a time.

| Case | error_summary | specific_error | users_affected | minutes_since_start | Expect |
|---|---|---|---|---|---|
| 1. Payments (default) | Lots of customers are calling to say checkout fails at the payment step. One customer, priya.sharma@gmail.com (+91 98765 43210), says her card 4532 1234 5678 9010 was charged twice. A colleague pasted this key from the logs: sk_live_9fA83kLm20QxYz77TT. | Payment failed. Please try again. (error 502) | around 800 | 25 | HIGH, ongoing → Payments backend; 4 details masked |
| 2. Wrong image | A couple of customers say a shoe is showing the wrong picture on its product page. | | a few | 5 | LOW, new → Catalog and search; no paging |
| 3. OTP SMS | Customers say they are not getting the OTP SMS, so they cannot log in. | OTP not received | about 150 | 90 | HIGH, prolonged → Accounts and login, plus Notifications |
| 4. Site down | The website is not opening for anyone, the app shows a spinning wheel. | 503 Service Unavailable | everyone | 10 | HIGH, new → Platform and infrastructure |

## Sample output (case 1)

**Final Output** returns one labelled field per line. Open it in n8n's *Schema* or *Table* view:

| Field | Value |
|---|---|
| 1. Severity | 🔴 HIGH · ongoing, 25 min since first report · about 800 customer(s) |
| 2. Team to contact | Payments backend |
| 3. On-call contact | payments-oncall@shopnow.example |
| 4. Escalation channel | #payments-oncall |
| 5. Also tell | Platform and infrastructure (platform-oncall@shopnow.example, #platform-incidents). Reason: Customers are seeing a 502 error during checkout, which can indicate infrastructure or gateway connectivity issues alongside payment logic problems. |
| 6. Do this first | Post in #payments-oncall now and email payments-oncall@shopnow.example. |
| 7. Message to send | Hello Payments team, checkout is failing with 502 errors and about 800 customers are affected, with some reporting double charges. Please pick this up promptly. |
| 8. Why this team | Payments backend owns payment processing and checkout failures where customers cannot complete purchases or report double charges. |
| 9. Checks | ✓ Agent answer could be read · ✓ Team found in Team Directory · ✓ Contacts match the Team Directory · ✓ First action fits high severity · ✓ Message tone fits "ongoing" urgency |
| 10. Privacy | 4 personal or secret detail(s) were masked before the AI saw the report. |

The wording of the action, message and reason comes from the model, so it changes from run to run. Whether an
additional team is named can change too: here the agent added Platform because of the 502 error, while another run
returned "No other team needed". Both are acceptable. Severity, urgency, the primary team, the contacts and the five
checks stay the same, because they come from fixed rules and the Team Directory.
