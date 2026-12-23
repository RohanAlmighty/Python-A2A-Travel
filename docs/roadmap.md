# 🗺️ Roadmap

Status of each capability. Items are checked off after they are tested end to end.

- [x] **Bookings data**: SQLite schema, synthetic seed data, and a seed verification script.
- [x] **Bookings agent (CLI)**: search flights and list bookings through a LangGraph agent.
- [x] **Bookings confirmation**: book a flight with a yes/no confirmation pause (`interrupt()` and `Command(resume=...)`) using `SqliteSaver`.
- [x] **Bookings over A2A**: expose the bookings agent as an A2A server on port `9001`, mapping `thread_id` to `context_id` and the confirmation pause to `TASK_STATE_INPUT_REQUIRED`.
- [x] **Support data**: `sqlite-vec` schema, synthetic resolved cases embedded with Gemini Embedding 2, and a similarity search check.
- [x] **Support agent (CLI)**: search past cases, propose a resolution, and record validated credits or refunds.
- [x] **Support over A2A**: expose the support agent as an A2A server on port `9002`.
- [x] **Host routing**: discover both Agent Cards and route questions with Gemini Decision 2.
- [x] **Host end-to-end**: multi-turn booking with a confirmation pause through the Host Agent on port `8000`.
- [x] **Web UI**: chat with the Host Agent in the browser, answer confirmations with yes/no buttons, and watch each request flow between agents through live status updates.
- [x] **Cancel and modify bookings**: cancel a booking or move it to another flight after a yes/no confirmation, with seats updated in the same transaction and safe retries.
- [x] **Follow-up questions**: route short follow-ups using the last exchange, and keep conversation history in the support agent.
- [x] **Agent-to-agent calls**: let one specialist agent ask another for help over A2A, limited to one hop, starting with the support agent requesting booking details from the bookings agent.
- [ ] **Hosted database**: keep data, vectors (`pgvector`), and checkpoints in one Supabase Postgres database, with `DB_BACKEND` to switch between it and local SQLite. Built and tested on a local Postgres. Still to check on Supabase.
- [ ] **Render deployment**: run all three agents in one Render web service backed by the hosted database, with only the Host reachable from outside.
- [ ] **Polish**: final documentation review, end-to-end run order, and cleanup.
