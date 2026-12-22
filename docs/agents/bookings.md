# 🛫 Travel & Bookings Agent

Handles flight search, existing bookings lookup, and flight reservations backed by SQLite (SQLAlchemy).

> ✅ **Status:** Data, CLI agent, confirmation pause, and A2A server built.

## 🎯 Responsibilities

- Search available flights by airport code or city name and optional departure date/month.
- List a traveler's existing bookings with flight details.
- Book a flight after explicit traveler confirmation, paused with `interrupt()` and resumed with the traveler's answer.
- Serve the same capabilities over A2A on port `9001` (REST binding, see [A2A Server](#-a2a-server)).

## 🧰 Tools

| Tool | Description |
| --- | --- |
| `search_flights` | Search flights with available seats between two airports or cities. |
| `list_my_bookings` | List all bookings for the current traveler. |
| `book_flight` | Reserve a seat after the traveler confirms. Pauses with `interrupt()` and resumes with `Command(resume=...)`. |

## 💾 Checkpoints

- `data/checkpoints-bookings.db`: LangGraph `SqliteSaver` checkpoints, stored in rollback-journal mode so the file works on synced folders. A paused booking survives a process restart and can be resumed with `--thread-id` (CLI) or the task's context ID (A2A).

## 🔌 A2A Server

Run the server (seeds the database on first start):

```bash
uv run python -B -m travel_a2a.bookings.server
```

| Item | Value |
| --- | --- |
| Agent Card | `http://127.0.0.1:9001/.well-known/agent-card.json` |
| Send a message | `POST /message:send` |
| Get a task | `GET /tasks/{id}` |
| Required header | `A2A-Version: 1.0` |
| Required request metadata | `traveler_email` (the traveler the agent serves) |

Each A2A `contextId` is the conversation thread. A booking waiting for confirmation returns `TASK_STATE_INPUT_REQUIRED`. Reply with a message that carries the same `taskId` and `contextId` and contains `yes` or `no`.

| LangGraph state | A2A task state |
| --- | --- |
| Running a tool or the model | `TASK_STATE_WORKING` |
| Waiting for yes or no | `TASK_STATE_INPUT_REQUIRED` |
| Reply ready | `TASK_STATE_COMPLETED` |
| Missing `traveler_email` | `TASK_STATE_FAILED` |

Tasks are held in memory, so they are lost on restart. Paused bookings are kept in the checkpoint database, so they can still be resumed by their context ID.

### 🔁 Retry Safety

Each booking stores the tool call ID as `request_id`, which is unique. If the server fails after the booking is saved but before the checkpoint is written, the client can resend the same confirmation with the same `contextId` (and no `taskId`). The agent then returns the existing booking instead of creating a second one, and the seat count changes only once.

## 📝 Prompt

- `src/travel_a2a/bookings/prompts/system.md` — system prompt template, filled with today's date and the traveler's email for each request.

## 🗄️ Data Model

Stored in `data/bookings.db` via SQLAlchemy ORM, seeded from synthetic JSON fixtures:

- `airports` — airport codes and city names for search resolution
- `travelers` — synthetic traveler profiles and loyalty tiers
- `flights` — scheduled routes, prices, and available seats
- `bookings` — confirmed reservations linking travelers to flights
- `itineraries` & `itinerary_days` — trip plans and daily summaries
- `preference_notes` — traveler seat and meal preferences

## 🛠️ Commands

See [Quickstart & Run Guide](../quickstart.md) for seeding and CLI commands.
