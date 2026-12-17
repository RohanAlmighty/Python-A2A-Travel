# 🧭 Host Agent

Orchestrates user conversations across specialist agents discovered dynamically via their A2A Agent Cards.

> ⏳ **Status:** Planned.

## 🎯 Responsibilities

- Discover the Travel & Bookings (`9001`) and Support (`9002`) Agent Cards over A2A.
- Route incoming questions with Gemini Decision 2 (`choice` over agent skills, `noul` yes/no per agent).
- Maintain multi-turn conversation state, forward `TASK_STATE_INPUT_REQUIRED` confirmation prompts, and write final replies using the chat model from `models.json`.
- Serve on port `8000`.

## 🗄️ Storage

- `data/checkpoints-host.db` — LangGraph `SqliteSaver` checkpoints.
