<div align="center">

# ✈️ Python-A2A-Travel

[![A2A](https://img.shields.io/badge/A2A%20PROTOCOL-2874d7?style=for-the-badge)](https://a2a-protocol.org/) [![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)](https://langchain-ai.github.io/langgraph/) [![Python](https://img.shields.io/badge/Python-FFD43B?style=for-the-badge&logo=python&logoColor=blue)](https://www.python.org/)

A multi-agent travel assistant built with LangGraph and the Agent-to-Agent (A2A) protocol.

</div>

Three A2A servers collaborate over `HTTP+JSON` (REST) using synthetic data:

| Agent | Stack | Capabilities |
| --- | --- | --- |
| 🛫 [**Travel & Bookings Agent**](docs/agents/bookings.md) | LangGraph, SQLite (SQLAlchemy) | Search flights, list bookings, book flights (with confirmation) |
| 🛟 [**Support Agent**](docs/agents/support.md) | LangGraph, `sqlite-vec`, Gemini Embedding 2 | Find similar past cases, propose resolutions, confirm credits and refunds |
| 🧭 [**Host Agent**](docs/agents/host.md) | LangGraph, Gemini Decision 2 | Discover agents, route questions, keep conversation state |

## ✅ Prerequisites

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)
- `GEMINI_API_KEY` set in `.env` (or in your shell environment)

## 🚀 Getting Started

```bash
cp .env.example .env
uv sync
```

## 📚 Documentation

| Document | Purpose |
| --- | --- |
| 🚀 [Quickstart & Run Guide](docs/quickstart.md) | Environment setup, database seeding, and runnable CLI/server commands |
| 🤖 [Models](docs/models.md) | Gemini model roles, specs, and official documentation links |
| 🗂️ [Project Structure](docs/project-structure.md) | Repository directory layout and module responsibilities |
| 🗺️ [Milestone Progress](docs/milestones.md) | Incremental build tracker from M0 through M10 |
| 🛫 [Travel & Bookings Agent](docs/agents/bookings.md) | Flight search, bookings lookup, and reservation data model |
| 🛟 [Support Agent](docs/agents/support.md) | Semantic case search (`sqlite-vec`) and credit/refund confirmation flow |
| 🧭 [Host Agent](docs/agents/host.md) | Agent Card discovery, Decision 2 routing, and multi-turn orchestration |

## 📄 License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
