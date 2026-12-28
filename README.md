<div align="center">

# ✈️ Python-A2A-Travel

[![A2A](https://img.shields.io/badge/A2A%20PROTOCOL-2874d7?style=for-the-badge)](https://a2a-protocol.org/) [![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraph/) [![Python](https://img.shields.io/badge/Python-FFD43B?style=for-the-badge&logo=python&logoColor=blue)](https://www.python.org/)

A multi-agent travel assistant built with LangGraph and the Agent-to-Agent (A2A) protocol.

</div>

Three A2A servers collaborate over `HTTP+JSON` (REST) using synthetic data:

| Agent | Stack | Capabilities |
| --- | --- | --- |
| 🛫 [**Bookings Agent**](docs/agents/bookings.md) | LangGraph, SQLite or Postgres (SQLAlchemy) | Search flights, list bookings, book, change, and cancel flights (with confirmation) |
| 🛟 [**Support Agent**](docs/agents/support.md) | LangGraph, `sqlite-vec` or `pgvector`, Gemini Embedding 2 | Find similar past cases, propose resolutions, record validated credits and refunds |
| 🧭 [**Host Agent**](docs/agents/host.md) | A2A client and server, Gemini Decision 2 | Discover agents, route questions, keep conversation state, serve the web UI |

## ✅ Prerequisites

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)
- `GEMINI_API_KEY` set in `.env` (or in your shell environment)

## 🚀 Getting Started

```bash
cp .env.example .env   # then add GEMINI_API_KEY and demo passwords (AARAV_PASSWORD / MAYA_PASSWORD)
uv sync
uv run python -B -m travel_a2a.run_all
```

This starts all three servers and seeds the databases on the first run. Data is stored in local SQLite files by default. To use a hosted Postgres database, see [Choose the Database](docs/quickstart.md#12-choose-the-database). Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) to chat, and press `Ctrl+C` to stop everything.

## 📚 Documentation

| Document | Purpose |
| --- | --- |
| 🚀 [Quickstart & Run Guide](docs/quickstart.md) | Environment setup, database seeding, and runnable CLI/server commands |
| 🤖 [Models](docs/models.md) | Gemini model roles, specs, and official documentation links |
| 🗂️ [Project Structure](docs/project-structure.md) | Repository directory layout and module responsibilities |
| 🗺️ [Roadmap](docs/roadmap.md) | Status of each capability and what is next |
| 🛫 [Bookings Agent](docs/agents/bookings.md) | Flight search, booking, changes, cancellations, and data model |
| 🛟 [Support Agent](docs/agents/support.md) | Semantic case search (`sqlite-vec` or `pgvector`) and validated credits and refunds |
| 🧭 [Host Agent](docs/agents/host.md) | Agent Card discovery, Decision 2 routing, multi-turn orchestration, and web UI |

## 📄 License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
