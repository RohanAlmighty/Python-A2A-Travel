# 🗂️ Project Structure

Modules are added as each capability is built. See [Roadmap](roadmap.md) for status.

```text
Python-A2A-Travel/
├── docs/
│   ├── agents/
│   │   ├── bookings.md            # 🛫 Bookings Agent guide
│   │   ├── support.md             # 🛟 Support Agent guide
│   │   └── host.md                # 🧭 Host Agent guide
│   ├── roadmap.md                 # 🗺️ Capability status and next steps
│   ├── models.md                  # 🤖 Model roles and specs
│   ├── project-structure.md       # 🗂️ This file
│   └── quickstart.md              # 🚀 Setup and runnable commands
├── src/
│   └── travel_a2a/
│       ├── __init__.py
│       ├── config.py              # ⚙️ Paths, env, Host address, model config, Gemini key and chat model
│       ├── models.json            # 🤖 Model IDs, stages, and roles (chat, routing, embedding)
│       ├── prompts.py             # 📝 Prompt template loader
│       ├── database.py            # 🔀 SQLite or Postgres switch and shared Postgres connections
│       ├── checkpointing.py       # 💾 Shared LangGraph checkpoint store (SQLite or Postgres)
│       ├── conversation.py        # 💬 Shared step that runs one message and recovers from a failed one
│       ├── run_all.py             # 🚀 Start Bookings, Support, and Host servers in one process (Ctrl+C stops all)
│       ├── bookings/              # 🛫 Bookings Agent (port 9001)
│       │   ├── db.py              # 🗄️ SQLAlchemy models and seed loader
│       │   ├── seed_data.json     # 🌱 Synthetic travelers, flights, and bookings
│       │   ├── tools.py           # 🧰 search_flights, list_my_bookings, book_flight, cancel_booking, modify_booking
│       │   ├── graph.py           # 🕸️ LangGraph state and graph
│       │   ├── executor.py        # 🔁 A2A executor: maps graph pauses to task states
│       │   ├── agent_card.py      # 📇 Agent Card and skills
│       │   ├── cli.py             # 💬 Command-line runner for the agent
│       │   ├── prompts/
│       │   │   └── system.md      # 📝 System prompt template
│       │   └── server.py          # 🌐 A2A REST server on port 9001
│       ├── support/               # 🛟 Support Agent (port 9002)
│       │   ├── db.py              # 🔍 Vector schema (sqlite-vec or pgvector), seeding, and similar-case search
│       │   ├── tools.py           # 🧰 search_past_cases, list_my_bookings, issue_credit, issue_refund
│       │   ├── graph.py           # 🕸️ LangGraph agent and checkpoints
│       │   ├── cli.py             # 💬 Command-line runner for the agent
│       │   ├── prompts/
│       │   │   └── system.md      # 📝 System prompt template
│       │   ├── embeddings.py      # 🧬 Gemini Embedding 2 calls (768 dimensions)
│       │   ├── seed_data.json     # 🌱 Synthetic resolved support cases
│       │   ├── agent_card.py      # 📇 Agent Card and skills
│       │   ├── executor.py        # 🔁 A2A executor: runs graph and publishes task states
│       │   └── server.py          # 🌐 A2A REST server on port 9002
│       └── host/                  # 🧭 Host Agent (port 8000)
│           ├── discovery.py       # 🔎 Agent Card discovery and skill index
│           ├── accounts.py        # 🔐 Accounts and sessions, scrypt password hashes, demo accounts
│           ├── auth.py            # 🔑 /auth/* routes, session middleware, sign-in rate limit
│           ├── reset.py           # ♻️ Token-protected /reset and /reset/all routes
│           ├── routing.py         # 🔀 Gemini Decision 2 skill routing (choice over skills plus other)
│           ├── delegate.py        # 📡 A2A message to a specialist and its reply
│           ├── agent.py           # 🧭 Conversation state, routing, and replies to paused tasks
│           ├── cli.py             # 💬 Command-line runner for the Host
│           ├── agent_card.py      # 📇 Agent Card and skill
│           ├── executor.py        # 🔁 A2A executor: publishes Host answers as task states
│           ├── server.py          # 🌐 A2A REST server and web page on port 8000
│           ├── web_page.py        # 📄 Chat page, 404 fallback page, and asset cache-busting
│           └── web/               # 🖥️ Web UI: index.html, reset.html, not_found.html, style.css, app.js, theme.js, favicon.svg, doodle.svg
├── .env.example
├── .gitignore
├── LICENSE
├── pyproject.toml
├── README.md
└── uv.lock
```
