# 🚀 Quickstart & Run Guide

## 1. Setup

```bash
cp .env.example .env
# Add your GEMINI_API_KEY to .env
uv sync
```

## 2. Seed the Bookings Database

Initialize `data/bookings.db` with synthetic travelers, airports, flights, bookings, itineraries, and preferences:

```bash
uv run python -B -m travel_a2a.bookings.db --reset
```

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
