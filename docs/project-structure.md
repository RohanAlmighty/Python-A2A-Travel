# 🗂️ Project Structure

Modules are created at the milestone that needs them. See [Milestone Progress](milestones.md) for the order.

```text
Python-A2A-Travel/
├── docs/
│   ├── agents/
│   │   ├── bookings.md            # 🛫 Travel & Bookings Agent guide
│   │   ├── support.md             # 🛟 Support Agent guide
│   │   └── host.md                # 🧭 Host Agent guide
│   ├── milestones.md              # 🗺️ Milestone tracker
│   ├── models.md                  # 🤖 Model roles and specs
│   ├── project-structure.md       # 🗂️ This file
│   └── quickstart.md              # 🚀 Setup and runnable commands
├── src/
│   └── travel_a2a/
│       ├── __init__.py
│       ├── config.py              # ⚙️ Paths, env, model config loader, Gemini chat model
│       ├── models.json            # 🤖 Model IDs, stages, and roles (chat, routing, embedding)
│       ├── prompts.py             # 📝 Prompt template loader (M2)
│       ├── a2a_utils.py           # 🔌 Shared A2A server/client and LangGraph-to-A2A executor bridge (M4+)
│       ├── bookings/              # 🛫 Travel & Bookings Agent (port 9001)
│       │   ├── db.py              # 🗄️ SQLAlchemy models and seed loader (M1)
│       │   ├── seed_data.json     # 🌱 Synthetic travelers, flights, and bookings (M1)
│       │   ├── tools.py           # 🧰 search_flights, list_my_bookings, book_flight (M2-M3)
│       │   ├── graph.py           # 🕸️ LangGraph state, graph, SqliteSaver (M2-M3)
│       │   ├── cli.py             # 💬 Command-line runner for the agent (M2)
│       │   ├── prompts/
│       │   │   └── system.md      # 📝 System prompt template (M2)
│       │   └── server.py          # 📇 Agent Card and A2A server (M4)
│       ├── support/               # 🛟 Support Agent (port 9002)
│       │   ├── db.py              # 🔍 sqlite-vec schema and Embedding 2 seeding/search (M5)
│       │   ├── graph.py           # 🕸️ LangGraph graph and credit/refund interrupt (M6)
│       │   └── server.py          # 📇 Agent Card and A2A server (M7)
│       └── host/                  # 🧭 Host Agent (port 8000)
│           ├── router.py          # 🔀 Agent Card discovery and Gemini Decision 2 routing (M8)
│           ├── graph.py           # 🕸️ Orchestrator graph and multi-turn state (M9)
│           └── server.py          # 🖥️ Host A2A server and CLI entrypoint (M9)
├── .env.example
├── .gitignore
├── LICENSE
├── pyproject.toml
└── README.md
```
