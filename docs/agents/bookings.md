# 🛫 Travel & Bookings Agent

Handles flight search, existing bookings lookup, and flight reservations backed by SQLite (SQLAlchemy).

## 🎯 Responsibilities

- Search available flights by airport code or city name and optional departure date/month.
- List a traveler's existing bookings with flight details.
- Book a flight after explicit traveler confirmation, paused with `interrupt()` and resumed with the traveler's answer.
- Expose capabilities over A2A on port `9001`.

## 🧰 Tools

| Tool | Status | Description |
| --- | --- | --- |
| `search_flights` | ✅ Ready | Search flights with available seats between two airports or cities. |
| `list_my_bookings` | ✅ Ready | List all bookings for the current traveler. |
| `book_flight` | ✅ Ready | Reserve a seat after the traveler confirms. Pauses with `interrupt()` and resumes with `Command(resume=...)`. |

## 💾 Checkpoints

- `data/checkpoints-bookings.db`: LangGraph `SqliteSaver` checkpoints. A paused booking survives a process restart and can be resumed with `--thread-id`.

## 📝 Prompt

- `src/travel_a2a/bookings/prompts/system.md` — system prompt template, filled with today's date and the traveler's email at startup.

## 🗄️ Data Model

Stored in `data/bookings.db` via SQLAlchemy ORM, seeded from synthetic JSON fixtures:

- `airports` — airport codes and city names for search resolution
- `travelers` — synthetic traveler profiles and loyalty tiers
- `flights` — scheduled routes, prices, and available seats
- `bookings` — confirmed reservations linking travelers to flights
- `itineraries` & `itinerary_days` — trip plans and daily summaries
- `preference_notes` — traveler seat and meal preferences

## 🚀 Running Standalone

See [Quickstart & Run Guide](../quickstart.md) for seeding and CLI commands.
