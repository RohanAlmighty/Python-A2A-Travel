# 🧭 Host Agent

Orchestrates user conversations across specialist agents discovered dynamically via their A2A Agent Cards.

> ⏳ **Status:** Planned (M8–M9).

## 🎯 Responsibilities

- Discover the Travel & Bookings (`9001`) and Support (`9002`) Agent Cards over A2A (M8).
- Route incoming questions with Gemini Decision 2 (`choice` over agent skills, `noul` yes/no per agent) (M8).
- Maintain multi-turn conversation state, forward `TASK_STATE_INPUT_REQUIRED` confirmation prompts, and write final replies using the chat model from `models.json` (M9).
- Serve on port `8000` (M9).

## 🗄️ Storage

- `data/checkpoints-host.db` — LangGraph `SqliteSaver` checkpoints (M9).
