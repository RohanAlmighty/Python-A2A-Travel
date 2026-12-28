# 🛟 Support Agent

Resolves travel support issues by searching past resolved cases by meaning using vector search (`sqlite-vec` or `pgvector`) and Gemini Embedding 2.

> ✅ **Status:** Data, CLI agent, and A2A server built.

## 🎯 Responsibilities

- Embed and index synthetic resolved support cases in a vector table.
- Search past cases by semantic similarity and propose a resolution.
- Record validated credits and refunds directly (bounded to booking prices or matched case amounts, with a duplicate guard per case and traveler).
- Expose capabilities over A2A on port `9002`.

## 🗄️ Storage

With SQLite, the data below is in local files. With Postgres, it is all in the `support` schema.

- `data/support.db` — `support_cases` table (case records), a `case_vectors` table with one 768-dimension vector per case (same ID), and `support_actions` (recorded credits and refunds).
- `data/checkpoints-support.db` — conversation history for the A2A server, so follow-up questions keep their context. The CLI saves its conversations here too, so a paused confirmation can be resumed with `--thread-id`.

## 🧰 Tools

| Tool | Description |
| --- | --- |
| `search_past_cases` | Find the closest resolved cases to the traveler's problem. |
| `list_my_bookings` | Ask the Bookings Agent over A2A (`9001`) for the traveler's bookings, with the price paid for each. Read-only, and the result is reused within a request. |
| `issue_credit` | Validate and record a travel credit. |
| `issue_refund` | Validate and record a refund. |

The traveler is fixed when the agent is built, so the model cannot act for another traveler.

Support never reads the bookings data directly, even when both agents share one Postgres database. Booking lookups go to the Bookings Agent over A2A, with the traveler's email in the request metadata. Bookings attaches the booking rows to its reply as a data part, and Support checks amounts against those rows, never against prices in the reply text. The Bookings server has to be running for `list_my_bookings`, and for any refund or credit that needs a booking price. If it cannot be reached, Support says so and records nothing. The `Support → Bookings` hop is one-way and read-only, so Bookings never calls Support.

## 💸 Credits and Refunds

- A refund or credit request without a reason gets one fixed question asking why. No case is searched and nothing is recorded until the traveler answers.
- An amount is accepted only if it equals a price on the traveler's bookings, or a dollar amount written in the matched case's resolution. Any other amount is rejected.
- A recorded action is saved to `support_actions` with a `request_id` set to the tool call ID. A retried call returns the saved action instead of recording a second one.
- A second credit or refund for the same case and traveler is refused.
- A case can store a `cancellation_fee_usd` for a non-refundable fare (`SUP-1005` has $50). For those cases, a credit must equal the price of a booking the traveler cancelled, minus the fee. A confirmed booking is refused, so the traveler cancels it first.
- A cancellation refund (`cancellation_refund` category, such as `SUP-1002` for an airline-cancelled flight) requires a booking at that price that the airline cancelled (`cancelled_by` is `airline`). The traveler's word is not enough: a confirmed booking, or one they cancelled themselves, is refused.
- The action must match the case's `resolution_type`, so a refund cannot be recorded against a credit or information case.
- Before recording a validated credit or refund, the graph pauses with `interrupt()` and asks the traveler to confirm (`yes` or `no`). Declining records nothing.
- Replies give the traveler the recorded action's reference (such as `SUPACT-0001`). The prompt tells the model to keep internal case references (such as `SUP-1002`) out of replies.
- Credits expire one year after they are issued (`expires_at`). Refunds do not expire.
- The `cancellation_fee_usd` and `expires_at` columns are part of the schema. A database created before they were added must be reset (`--reset`).

## 🧭 Agent CLI

Ask about a problem:

```bash
uv run python -B -m travel_a2a.support.cli --traveler aarav.mehta@example.com "My flight to Singapore was cancelled, I want my money back"
```

The CLI also needs the Bookings server (`9001`) running for booking lookups.

The system prompt is in `src/travel_a2a/support/prompts/system.md`. It is filled with today's date and the traveler's email for each run.

## 🔌 A2A Server

Run the server (ensures the support database is ready on startup). Start the Bookings server first, or use `run_all`, so booking lookups work:

```bash
uv run python -B -m travel_a2a.support.server
```

| Item | Value |
| --- | --- |
| Agent Card | `http://127.0.0.1:9002/.well-known/agent-card.json` |
| Send a message | `POST /message:send` |
| Get a task | `GET /tasks/{id}` |
| Required header | `A2A-Version: 1.0` |
| Required request metadata | `traveler_email` (the traveler the agent serves) |

| LangGraph state | A2A task state |
| --- | --- |
| Running a tool or the model | `TASK_STATE_WORKING` |
| Waiting for yes/no confirmation | `TASK_STATE_INPUT_REQUIRED` |
| Reply ready | `TASK_STATE_COMPLETED` |
| Missing `traveler_email` | `TASK_STATE_FAILED` |

Each A2A `contextId` is one conversation. Tasks are held in memory, so they are lost on restart. Conversation history and recorded credits and refunds are kept in the database.

## 📚 Seed Data

`src/travel_a2a/support/seed_data.json` holds 10 synthetic resolved cases covering delay compensation, cancellation refunds, lost baggage, name corrections, non-refundable cancellations, seat changes, schedule-change rebookings, duplicate charges, special meals, and fare differences. Each case has a `case_ref`, `category`, `title`, `problem`, `resolution`, and `resolution_type` (`credit`, `refund`, `rebooking`, `correction`, `information`, or `waiver`).

## 🔍 Embeddings and Search

- Each case is embedded as its title and problem-plus-resolution text, using the document prefix `title: {title} | text: {content}`.
- A question is embedded with the query prefix `task: search result | query: {query}`. Gemini Embedding 2 takes the task in the text, not a `task_type` parameter.
- Vectors are 768 dimensions (`EMBEDDING_DIMENSIONS` in `support/embeddings.py`). The model ID comes from `models.json`.
- Search returns the closest cases by distance, where a lower distance means a closer match.

## 🛠️ Commands

Seed the index (calls Gemini once per case; skipped if the database already has cases):

```bash
uv run python -B -m travel_a2a.support.db
```

Search past cases:

```bash
uv run python -B -m travel_a2a.support.db --search "my flight was cancelled and I want my money back"
```

Run the seed step with `--reset` after changing `seed_data.json`. Every case is embedded again, and recorded credits and refunds are deleted.

The database also needs `support_actions`, which is added automatically to an existing database the first time the CLI runs. `--reset` is not needed for that.
