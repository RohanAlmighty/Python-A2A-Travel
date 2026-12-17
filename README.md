<div align="center">

# Python-A2A-Travel

[![A2A](https://img.shields.io/badge/A2A%20PROTOCOL-2874d7?style=for-the-badge)](https://a2a-protocol.org/) [![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraph/) [![Python](https://img.shields.io/badge/Python-FFD43B?style=for-the-badge&logo=python&logoColor=blue)](https://www.python.org/)

A runnable multi-agent travel assistant proof-of-concept communicating over the Agent-to-Agent (A2A) protocol.

</div>

Synthetic data only. Three A2A servers collaborate over `HTTP+JSON` (REST):

| Agent | Stack | Port | Storage (`~/.cache/python-a2a-travel/`) |
| --- | --- | --- | --- |
| **Travel & Bookings Agent** | LangGraph, SQLite (`sqlite3`) | `9001` | `bookings.db`, `checkpoints-bookings.db` |
| **Support Agent** | LangGraph, `sqlite-vec`, Gemini Embedding 2 | `9002` | `support.db`, `checkpoints-support.db` |
| **Host Agent** | LangGraph, Gemini Decision 2 | `8000` | `checkpoints-host.db` |

All SQLite databases and checkpoints live under `~/.cache/python-a2a-travel/`, outside OneDrive, to avoid file-sync locking errors.

## Prerequisites

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)
- `GEMINI_API_KEY` set in `.env` (or in your shell environment)

## Getting Started

Install dependencies:

```bash
uv sync
```

## Configuration

Local settings live in `.env` at the project root (not tracked by git). Copy the template if needed:

```bash
cp .env.example .env
```

- `LLM_PROVIDER`: Default provider (`gemini`, `groq`, or `ollama`).
- `GEMINI_API_KEY`: Required for Gemini chat, Decision 2 routing, and Embedding 2.
- `GROQ_API_KEY`: Required only when using Groq.

## Project Structure

- `pyproject.toml`: Python 3.12 project metadata and dependencies.
- `.env.example`: Template for the local `.env` file.
- `.gitignore`: Git ignore rules for secrets, caches, virtualenvs, and SQLite files.
- `LICENSE`: MIT License.
- `README.md`: Project overview, milestone progress, and run commands.

## Milestone Progress

Built incrementally, one runnable milestone at a time.

- [ ] **M0 — Skeleton**: `uv` project, dependencies, `LICENSE`, `.env.example`, `.gitignore`, `.env`, and initial `README.md`.
- [ ] **M1 — Bookings data**: SQLite schema, synthetic seed data, and seed verification script.
- [ ] **M2 — Bookings agent standalone**: LangGraph graph with `search_flights` and `list_my_bookings` via CLI.
- [ ] **M3 — Bookings with interrupt**: Add `book_flight` with `interrupt()` / `Command(resume=...)` and `SqliteSaver`.
- [ ] **M4 — Bookings over A2A**: Wrap M3 in an `AgentExecutor` (`thread_id` ↔ `context_id`, `interrupt()` ↔ `TASK_STATE_INPUT_REQUIRED`) on port `9001`.
- [ ] **M5 — Support data**: `sqlite-vec` schema, synthetic resolved cases embedded with Gemini Embedding 2, and search verification script.
- [ ] **M6 — Support agent standalone**: LangGraph graph that searches cases, proposes a resolution, and pauses on credit/refund with `interrupt()`.
- [ ] **M7 — Support over A2A**: Wrap M6 in an A2A server on port `9002`.
- [ ] **M8 — Host routing**: Discover both Agent Cards and route questions with Gemini Decision 2.
- [ ] **M9 — Host end-to-end**: Multi-turn booking with confirmation pause through the Host Agent on port `8000`.
- [ ] **M10 — Polish**: Final `README.md` review with end-to-end run order and cleanup.

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
