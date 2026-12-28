# 🛫 Bookings Agent

Handles flight search, existing bookings lookup, and booking, changing, and cancelling flights, backed by SQLite or Postgres (SQLAlchemy).

> ✅ **Status:** Data, CLI agent, confirmation pause, and A2A server built.

## 🎯 Responsibilities

- Search available flights by airport code or city name and optional departure date/month.
- List a traveler's existing bookings with flight details.
- Book a flight after explicit traveler confirmation, paused with `interrupt()` and resumed with the traveler's answer.
- Cancel a booking, or move it to another flight, with the same confirmation step.
- Serve the same capabilities over A2A on port `9001` (REST binding, see [A2A Server](#-a2a-server)).

## 🧰 Tools

| Tool | Description |
| --- | --- |
| `search_flights` | Search flights with available seats between two airports or cities. |
| `list_my_bookings` | List the current traveler's active bookings with prices. Cancelled ones are included only when the traveler asks for them. |
| `book_flight` | Reserve a seat after the traveler confirms. Pauses with `interrupt()` and resumes with `Command(resume=...)`. |
| `cancel_booking` | Cancel a booking and release its seat after the traveler confirms. |
| `modify_booking` | Move a booking to another flight after the traveler confirms. Keeps the booking reference. |

## 🔄 Cancelling and Changing Bookings

- Only the traveler's own confirmed bookings can change, and only until the departure date has passed.
- The confirmation shows the booking and, for a change, both flights and the price difference. If the traveler has another booking to the same city, it is named too, so a wrong pick is easy to spot.
- The booking and the seats on both flights are updated in one transaction. If the new flight sells out first, nothing changes.
- Any answer other than yes changes nothing. An answer that is neither yes nor no, such as "the JL-030 one", is handled as a new request, with its own confirmation.
- A cancelled booking is kept in the database with status `CANCELLED`, but is hidden from the bookings list unless the traveler asks for it.
- No money moves. Cancelling does not issue a refund, and price differences are shown but not charged. The [Support Agent](support.md) handles refunds.

## 💾 Checkpoints

- **SQLite:** `data/checkpoints-bookings.db`, in rollback-journal mode so the file works on synced folders.
- **Postgres:** checkpoint tables in the `bookings` schema.

A paused booking survives a process restart and can be resumed with `--thread-id` (CLI) or the task's context ID (A2A).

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

When the agent lists bookings, the reply also carries the rows as an A2A data part (`{"bookings": [...]}`), so another agent can read exact prices without parsing the text. The [Support Agent](support.md) uses this.

Tasks are held in memory, so they are lost on restart. Paused confirmations are kept in the checkpoint database, so they can still be resumed by their context ID.

### 🔁 Retry Safety

Each booking stores the tool call ID as `request_id`, which is unique. If the server fails after the booking is saved but before the checkpoint is written, the client can resend the same confirmation with the same `contextId` (and no `taskId`). The agent then returns the existing booking instead of creating a second one, and the seat count changes only once. Cancellations and changes work the same way, using the `request_id` in `booking_changes`.

If a message fails partway, the next one in the same conversation finishes it first and is then answered too. A repeated message is answered once. A yes or no sent after a failure never approves a confirmation the traveler has not seen: it is shown first. The Support Agent works the same way.

## 📝 Prompt

- `src/travel_a2a/bookings/prompts/system.md` — system prompt template, filled with today's date and the traveler's email for each request.

## 🗄️ Data Model

Stored in `data/bookings.db`, or in the `bookings` schema on Postgres, via SQLAlchemy ORM, seeded from synthetic JSON fixtures:

- `airports` — airport codes and city names for search resolution
- `travelers` — synthetic traveler profiles and loyalty tiers
- `flights` — scheduled routes, prices, and available seats
- `bookings` — reservations linking travelers to flights, with `cancelled_by` (`traveler` or `airline`) once cancelled
- `booking_changes` — confirmed cancellations and flight changes, added automatically to an existing database
- `itineraries` & `itinerary_days` — trip plans and daily summaries
- `preference_notes` — traveler seat and meal preferences

Cancelling through the agent always sets `cancelled_by` to `traveler`. Airline cancellations exist only in the seed data. A database created before this column was added must be reset.

### Seed Data

`src/travel_a2a/bookings/seed_data.json` holds two travelers and their bookings, including one the airline cancelled (`TRV-7350`), and flights in January and February 2027. Most routes start in India, with domestic flights between Indian cities and international flights to Asia, the Gulf, Europe, North America, and Australia.

An existing database keeps its old data when this file changes. Reset it to load the new flights, which also deletes every booking and change made since: use `--reset` (see [Quickstart](../quickstart.md)) or the [`/reset` route](host.md#reset-the-demo-data).

## 🛠️ Commands

See [Quickstart & Run Guide](../quickstart.md) for seeding and CLI commands.
