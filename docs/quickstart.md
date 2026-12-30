# 🚀 Quickstart & Run Guide

## 1. Setup

```bash
cp .env.example .env
# Add your GEMINI_API_KEY and demo passwords (AARAV_PASSWORD / MAYA_PASSWORD) to .env
uv sync
```

## 2. Seed the Bookings Database

Initialize `data/bookings.db` with synthetic travelers, airports, flights, bookings, itineraries, and preferences:

```bash
uv run python -B -m travel_a2a.bookings.db --reset
```

The servers and the CLI also seed the database on first use. `--reset` deletes every booking and change you have made, so run it only when you want to start over.

## 3. Run the Bookings Agent CLI

Search flights:

```bash
uv run python -B -m travel_a2a.bookings.cli --traveler aarav.mehta@example.com "Find a flight from Delhi to Tokyo in January 2027"
```

List existing bookings:

```bash
uv run python -B -m travel_a2a.bookings.cli --traveler aarav.mehta@example.com "What bookings do I have?"
```

## 4. Book a Flight with Confirmation

The agent pauses and asks for a yes or no before saving the booking. Answer at the `>` prompt.

```bash
uv run python -B -m travel_a2a.bookings.cli --traveler aarav.mehta@example.com "Book AI-306 for me"
```

If you stop before answering, the CLI prints a `Thread ID`. Resume that booking later from a new process:

```bash
uv run python -B -m travel_a2a.bookings.cli --traveler aarav.mehta@example.com --thread-id <THREAD_ID>
```

Change or cancel a booking the same way. Use a booking reference from the list in section 3:

```bash
uv run python -B -m travel_a2a.bookings.cli --traveler aarav.mehta@example.com "Move booking TRV-8421 to flight BA-142"
uv run python -B -m travel_a2a.bookings.cli --traveler aarav.mehta@example.com "Cancel booking TRV-8421"
```

## 5. Run the Bookings A2A Server

Start the server on port `9001`:

```bash
uv run python -B -m travel_a2a.bookings.server
```

In a second terminal, fetch the Agent Card:

```bash
curl -s http://127.0.0.1:9001/.well-known/agent-card.json
```

Ask a question. Every request needs the `A2A-Version` header and the `traveler_email` metadata:

```bash
curl -s -X POST http://127.0.0.1:9001/message:send \
  -H 'Content-Type: application/json' \
  -H 'A2A-Version: 1.0' \
  -d '{"message":{"messageId":"msg-1","role":"ROLE_USER","parts":[{"text":"Book AI-306 for me"}]},"metadata":{"traveler_email":"aarav.mehta@example.com"}}'
```

The response is a task in `TASK_STATE_INPUT_REQUIRED`. Answer with the `taskId` and `contextId` from that response:

```bash
curl -s -X POST http://127.0.0.1:9001/message:send \
  -H 'Content-Type: application/json' \
  -H 'A2A-Version: 1.0' \
  -d '{"message":{"messageId":"msg-2","role":"ROLE_USER","taskId":"<TASK_ID>","contextId":"<CONTEXT_ID>","parts":[{"text":"yes"}]},"metadata":{"traveler_email":"aarav.mehta@example.com"}}'
```

## 6. Seed and Search the Support Index

Embed the synthetic resolved cases into `data/support.db` (one Gemini call per case):

```bash
uv run python -B -m travel_a2a.support.db
```

This is skipped if cases already exist. Add `--reset` to rebuild the index, which also deletes every recorded credit and refund.

Search the index for past cases similar to a traveler's question:

```bash
uv run python -B -m travel_a2a.support.db --search "my flight was cancelled and I want my money back"
```

The top match should be `SUP-1002`, the refund for an airline-cancelled flight.

## 7. Run the Support Agent CLI

Describe a problem. The agent searches past cases, proposes a resolution, and records a validated credit or refund when applicable. Start the Bookings server first (`9001`), because booking lookups go to it over A2A:

```bash
uv run python -B -m travel_a2a.support.cli --traveler aarav.mehta@example.com "The airline cancelled my flight to Istanbul, I want my money back"
```

The seed data has this booking (`TRV-7350`) as cancelled by the airline, so the agent asks you to confirm a full $430 refund. Type `yes` at the `>` prompt to record it, or `no` to record nothing.

The same question about the Singapore flight (`TRV-8421`) is refused, because that booking is still confirmed. If you cancel it yourself, you can get a $360 travel credit ($410 minus the $50 fee), not a refund.

## 8. Run the Support A2A Server

Start the server on port `9002`. Keep the Bookings server from section 5 running, because booking lookups go to it:

```bash
uv run python -B -m travel_a2a.support.server
```

In a second terminal, fetch the Agent Card:

```bash
curl -s http://127.0.0.1:9002/.well-known/agent-card.json
```

Send a support request (requires `A2A-Version: 1.0` and `metadata.traveler_email`):

```bash
curl -s -X POST http://127.0.0.1:9002/message:send \
  -H 'Content-Type: application/json' \
  -H 'A2A-Version: 1.0' \
  -d '{"message":{"messageId":"msg-1","role":"ROLE_USER","parts":[{"text":"The airline cancelled my flight to Istanbul, I want my money back"}]},"metadata":{"traveler_email":"aarav.mehta@example.com"}}'
```

If the refund is allowed, the task returns `TASK_STATE_INPUT_REQUIRED`. Answer it with the `taskId` and `contextId`, as in section 5. If the refund was already recorded in section 7, the reply explains why nothing was recorded.

## 9. Route Questions with the Host Agent

The Host reads the Agent Cards of the Bookings and Support servers, so start both first (sections 5 and 8). In a third terminal:

```bash
uv run python -B -m travel_a2a.host.cli "What bookings do I have?" --traveler aarav.mehta@example.com
uv run python -B -m travel_a2a.host.cli "Find me flights from Delhi to Tokyo" --traveler aarav.mehta@example.com
uv run python -B -m travel_a2a.host.cli "My checked bag did not arrive. What can I do?" --traveler aarav.mehta@example.com
uv run python -B -m travel_a2a.host.cli "Write me a poem about the sea" --traveler aarav.mehta@example.com
```

Each run prints the route (skill and agent), then the reply. The last command is out of scope, so no specialist is called.

Book a flight and type `yes` or `no` at the `>` prompt. Answering `yes` saves the booking:

```bash
uv run python -B -m travel_a2a.host.cli "Book flight JL-030 from Delhi to Tokyo on 2027-01-18" --traveler aarav.mehta@example.com
```

## 10. Run the Host A2A Server

With the Bookings and Support servers running, start the Host on port `8000`:

```bash
uv run python -B -m travel_a2a.host.server
```

The Host needs a signed-in session. In another terminal, sign in as Aarav with the password you set in `AARAV_PASSWORD` (see section 11), keeping the cookie in `cookies.txt`:

```bash
curl -s -c cookies.txt -X POST http://127.0.0.1:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"aarav.mehta@example.com","password":"<AARAV_PASSWORD>"}'
```

Then request a booking with that cookie:

```bash
curl -s -b cookies.txt -X POST http://127.0.0.1:8000/message:send \
  -H 'Content-Type: application/json' \
  -H 'A2A-Version: 1.0' \
  -d '{"message":{"messageId":"msg-1","role":"ROLE_USER","parts":[{"text":"Book flight JL-030 from Delhi to Tokyo on 2027-01-18"}]}}'
```

The task returns `TASK_STATE_INPUT_REQUIRED`. Reply with its `id` as `taskId` and its `contextId`:

```bash
curl -s -b cookies.txt -X POST http://127.0.0.1:8000/message:send \
  -H 'Content-Type: application/json' \
  -H 'A2A-Version: 1.0' \
  -d '{"message":{"messageId":"msg-2","taskId":"<task id>","contextId":"<context id>","role":"ROLE_USER","parts":[{"text":"yes"}]}}'
```

## 11. Run All Servers at Once & Use the Web UI

Start the Bookings (9001), Support (9002), and Host (8000) servers with a single command:

```bash
uv run python -B -m travel_a2a.run_all
```

Press `Ctrl+C` in that terminal to stop all three servers together. If a port is already in use, the command stops and tells you which one.

By default only this machine can reach the Host. To listen on all interfaces or another port, set `HOST` and `PORT` in `.env`. `PUBLIC_URL` sets the address the Host advertises in its Agent Card. The Host also answers `GET /health` with `{"status": "ok"}`.

Then open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in a browser. Sign in as Aarav or Maya, then ask a question and watch the request move between agents. Answering **Yes** to a booking saves it.

Set these in `.env` first:

- `AARAV_PASSWORD` and `MAYA_PASSWORD`: passwords for the demo accounts, at least 8 characters each. The accounts are created when the Host starts.
- `INVITE_CODE`: lets new travelers create an account from the sign-in page. Leave it unset to turn sign-up off.
- `RESET_TOKEN`: optional. Enables the reset routes in [Reset the Demo Data](agents/host.md#reset-the-demo-data).

## 12. Choose the Database

`DB_BACKEND` in `.env` decides where data, vectors, and checkpoints are stored. Restart the servers after changing it.

| `DB_BACKEND` | Storage |
| --- | --- |
| `sqlite` (default) | Local files in `data/` |
| `postgres` | One Postgres database, set in `DATABASE_URL` |

To use Postgres (with `pgvector` available):

1. Use a direct or **session pooler** connection URL (port `5432`). Transaction poolers (port `6543`) do not work here because they drop session settings.
2. Set both values in `.env`. Percent-encode special characters in the password, for example `@` as `%40`:

   ```bash
   DB_BACKEND=postgres
   DATABASE_URL=postgresql://<USER>:<PASSWORD>@<HOST>:5432/<DATABASE>
   ```

3. Start the app as usual. The first start creates the `bookings`, `support`, and `accounts` schemas and loads the synthetic data.

The two backends are separate, so bookings made on one do not appear on the other. If the Postgres settings are missing or the database cannot be reached, the servers stop with an error instead of switching to SQLite. `--reset` acts on the selected backend.

To reset the data on a running server, including a hosted one, use the token-protected routes in [Reset the Demo Data](agents/host.md#reset-the-demo-data). `/reset` clears bookings and support and keeps accounts. `/reset/all` also deletes every account and recreates the two demo travelers from their passwords.
