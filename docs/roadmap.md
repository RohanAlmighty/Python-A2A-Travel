# 🗺️ Roadmap

Status of each capability. Items are checked off after they are tested end to end.

- [x] **Bookings data**: SQLite schema, synthetic seed data, and a seed verification script.
- [x] **Bookings agent (CLI)**: search flights and list bookings through a LangGraph agent.
- [x] **Bookings confirmation**: book a flight with a yes/no confirmation pause (`interrupt()` and `Command(resume=...)`) using `SqliteSaver`.
- [ ] **Bookings over A2A**: expose the bookings agent as an A2A server on port `9001`, mapping `thread_id` to `context_id` and the confirmation pause to `TASK_STATE_INPUT_REQUIRED`.
- [ ] **Support data**: `sqlite-vec` schema, synthetic resolved cases embedded with Gemini Embedding 2, and a similarity search check.
- [ ] **Support agent (CLI)**: search past cases, propose a resolution, and pause for credit or refund confirmation.
- [ ] **Support over A2A**: expose the support agent as an A2A server on port `9002`.
- [ ] **Host routing**: discover both Agent Cards and route questions with Gemini Decision 2.
- [ ] **Host end-to-end**: multi-turn booking with a confirmation pause through the Host Agent on port `8000`.
- [ ] **Polish**: final documentation review, end-to-end run order, and cleanup.
