# 🗺️ Milestone Progress

Built incrementally, one runnable step at a time.

- [ ] **M0 — Skeleton**: `uv` project, dependencies, `LICENSE`, `.env.example`, `.gitignore`, `.env`, and initial docs.
- [ ] **M1 — Bookings data**: 🗄️ SQLite schema, synthetic seed data, and seed verification script.
- [ ] **M2 — Bookings agent standalone**: 🛫 LangGraph graph with `search_flights` and `list_my_bookings` via CLI.
- [ ] **M3 — Bookings with interrupt**: ⏸️ Add `book_flight` with `interrupt()` / `Command(resume=...)` and `SqliteSaver`.
- [ ] **M4 — Bookings over A2A**: 🔌 Wrap M3 in an `AgentExecutor` (`thread_id` ↔ `context_id`, `interrupt()` ↔ `TASK_STATE_INPUT_REQUIRED`) on port `9001`.
- [ ] **M5 — Support data**: 🔍 `sqlite-vec` schema, synthetic resolved cases embedded with Gemini Embedding 2, and search verification script.
- [ ] **M6 — Support agent standalone**: 🛟 LangGraph graph that searches cases, proposes a resolution, and pauses on credit/refund with `interrupt()`.
- [ ] **M7 — Support over A2A**: 🔌 Wrap M6 in an A2A server on port `9002`.
- [ ] **M8 — Host routing**: 🧭 Discover both Agent Cards and route questions with Gemini Decision 2.
- [ ] **M9 — Host end-to-end**: 🤝 Multi-turn booking with confirmation pause through the Host Agent on port `8000`.
- [ ] **M10 — Polish**: ✨ Final documentation review with end-to-end run order and cleanup.
