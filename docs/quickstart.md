# 🚀 Quickstart & Run Guide

## 1. Setup

```bash
cp .env.example .env
# Add your GEMINI_API_KEY to .env
uv sync
```

## 2. Seed the Bookings Database (M1)

Initialize `data/bookings.db` with synthetic travelers, airports, flights, bookings, itineraries, and preferences:

```bash
uv run python -B -m travel_a2a.bookings.db --reset
```

## 3. Run the Bookings Agent CLI (M2)

Search flights:

```bash
uv run python -B -m travel_a2a.bookings.cli --traveler aarav.mehta@example.com "Find a flight from Delhi to Tokyo in January 2027"
```

List existing bookings:

```bash
uv run python -B -m travel_a2a.bookings.cli --traveler aarav.mehta@example.com "What bookings do I have?"
```
