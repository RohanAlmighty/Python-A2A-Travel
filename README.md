<div align="center">

# ✈️ Python-A2A-Travel

[![A2A](https://img.shields.io/badge/A2A%20PROTOCOL-2874d7?style=for-the-badge)](https://a2a-protocol.org/) [![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraph/) [![Python](https://img.shields.io/badge/Python-FFD43B?style=for-the-badge&logo=python&logoColor=blue)](https://www.python.org/)

A multi-agent travel assistant built with LangGraph and the Agent-to-Agent (A2A) protocol.

</div>

Three A2A servers collaborate over `HTTP+JSON` (REST) using synthetic data:

| Agent | Stack | Capabilities |
| --- | --- | --- |
| 🛫 **Travel & Bookings Agent** | LangGraph, SQLite (SQLAlchemy) | Search flights, list bookings, book flights (with confirmation) |
| 🛟 **Support Agent** | LangGraph, `sqlite-vec`, Gemini Embedding 2 | Find similar past cases, propose resolutions, confirm credits and refunds |
| 🧭 **Host Agent** | LangGraph, Gemini Decision 2 | Discover agents, route questions, keep conversation state |

## ✅ Prerequisites

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)
- `GEMINI_API_KEY` set in `.env` (or in your shell environment)

## 🚀 Getting Started

```bash
cp .env.example .env
uv sync
```

Seed the bookings database and print sample flights (M1):

```bash
uv run python -B -m travel_a2a.bookings.db
```

## 📚 Documentation

- 🗺️ [Milestone Progress](docs/milestones.md)
- 🗂️ [Project Structure](docs/project-structure.md)

## 📄 License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
