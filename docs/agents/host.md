# 🧭 Host Agent

Routes traveler questions to specialist agents discovered through their A2A Agent Cards.

> 🚧 **Status:** Routing built (discovery, Decision 2 routing, delegation, and CLI). The server on port `8000` and multi-turn replies are next.

## 🎯 Responsibilities

- Discover the Travel & Bookings (`9001`) and Support (`9002`) Agent Cards over A2A.
- Route each question with one Gemini Decision 2 `choice` question over the discovered skills, plus `other`.
- Send the question to the chosen specialist over A2A and return its reply unchanged.
- Answer out-of-scope questions with a list of what the Host can help with. No specialist is called.

Planned for Host end-to-end: forward follow-up replies to a paused `TASK_STATE_INPUT_REQUIRED` task, keep multi-turn state, and serve on port `8000`.

## 🔀 Routing

| Setting | Value |
| --- | --- |
| Model | `gemini-decision-2` (`routing` in `models.json`), Decisions API on `v1beta` |
| Question | `route`, type `choice`, asked on every message |
| Options | Each discovered skill ID, described by its name and description from the card, plus `other` |
| Threshold | `0.5` (`ROUTE_CONFIDENCE_THRESHOLD`). A skill must hold a majority of the probability. |

Skill descriptions come from the Agent Cards, so a new specialist with new skills needs no routing code change.

### Why the threshold is 0.5

Live checks showed that out-of-scope questions score `other` at about 0.99. Real support questions split between a support skill and `other`: a checked-bag complaint scored `search_past_cases` at 0.58 with `other` at 0.39, and a hotel double charge scored `issue_refund` at 0.69. A 0.6 threshold sent those valid requests to the out-of-scope reply, so the threshold is 0.5. The `other` option handles scope, and the threshold only guards against a split between skills.

## 📡 Delegation

- The Host sends one `SendMessageRequest` over the `HTTP+JSON` binding, with streaming off, and waits for the final task.
- The traveler email goes in request metadata as `traveler_email`, the same key the specialists read.
- The specialist's reply passes through unchanged. The Host does not rewrite it, so amounts and booking references stay exact.
- The A2A task state is returned with the reply. A `TASK_STATE_INPUT_REQUIRED` reply is shown with a note. Its follow-up is handled in Host end-to-end.

## 🧩 Modules

| Module | Role |
| --- | --- |
| `discovery.py` | Fetches Agent Cards and indexes skills by ID. Rejects duplicate skill IDs. |
| `routing.py` | Builds the choice question and calls the Decisions API. Holds the threshold. |
| `delegate.py` | Sends one message to a specialist over A2A and reads the reply and task state. |
| `agent.py` | Routes one question, then delegates or returns the out-of-scope reply. |
| `cli.py` | Command-line runner that prints the route and the reply. |

## 💬 Agent CLI

Start the Travel & Bookings server (`9001`) and the Support server (`9002`) first. The Host discovers both at startup.

```bash
uv run python -B -m travel_a2a.host.cli "What bookings do I have?" --traveler aarav.mehta@example.com
```

The output shows the chosen skill, the agent, and the confidence, then the reply.

## 🗄️ Storage

None yet. Host end-to-end adds `data/checkpoints-host.db` for multi-turn state.

## ⚠️ Current Limits

- One specialist per question. A question that needs both agents is routed to the best single skill.
- Routing is stateless. Each question is routed on its own.
- A confirmation prompt from a specialist is shown, but the Host does not yet send the yes or no back.

## 🛠️ Commands

```bash
uv run python -B -m travel_a2a.host.cli "<question>" --traveler <email>
```
