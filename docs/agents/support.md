# 🛟 Support Agent

Resolves travel support issues by searching past resolved cases by meaning using `sqlite-vec` and Gemini Embedding 2.

> 🟡 **Status:** Data step built (seed and search). The agent and A2A server are planned.

## 🎯 Responsibilities

- Embed and index synthetic resolved support cases in `sqlite-vec`.
- Search past cases by semantic similarity and propose a resolution.
- Pause with `interrupt()` for explicit confirmation before issuing any credit or refund.
- Expose capabilities over A2A on port `9002`.

## 🗄️ Storage

- `data/support.db` — `support_cases` table (case records) and a `sqlite-vec` `case_vectors` table with one 768-dimension vector per case, stored under the same ID.
- `data/checkpoints-support.db` — LangGraph `SqliteSaver` checkpoints (planned).

## 📚 Seed Data

`src/travel_a2a/support/seed_data.json` holds 10 synthetic resolved cases covering delay compensation, cancellation refunds, lost baggage, name corrections, non-refundable cancellations, seat changes, schedule-change rebookings, duplicate charges, special meals, and fare differences. Each case has a `case_ref`, `category`, `title`, `problem`, `resolution`, and `resolution_type` (`credit`, `refund`, `rebooking`, `correction`, `information`, or `waiver`).

## 🔍 Embeddings and Search

- Each case is embedded as its title and problem-plus-resolution text, using the document prefix `title: {title} | text: {content}`.
- A question is embedded with the query prefix `task: search result | query: {query}`. Gemini Embedding 2 takes the task in the text, not a `task_type` parameter.
- Vectors are 768 dimensions (`EMBEDDING_DIMENSIONS` in `support/embeddings.py`). The model ID comes from `models.json`.
- Search returns the closest cases by distance, where a lower distance means a closer match.

## 🧭 Commands

Seed the index (calls Gemini once per case; skipped if the database already has cases):

```bash
uv run python -B -m travel_a2a.support.db --reset
```

Search past cases:

```bash
uv run python -B -m travel_a2a.support.db --search "my flight was cancelled and I want my money back"
```

Run the seed step with `--reset` after changing `seed_data.json`. The file is rebuilt and every case is embedded again.
