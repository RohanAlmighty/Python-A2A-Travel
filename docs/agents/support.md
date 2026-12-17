# 🛟 Support Agent

Resolves travel support issues by searching past resolved cases by meaning using `sqlite-vec` and Gemini Embedding 2.

> ⏳ **Status:** Planned (M5–M7).

## 🎯 Responsibilities

- Embed and index synthetic resolved support cases in `sqlite-vec` (M5).
- Search past cases by semantic similarity and propose a resolution (M6).
- Pause with `interrupt()` for explicit confirmation before issuing any credit or refund (M6).
- Expose capabilities over A2A on port `9002` (M7).

## 🗄️ Storage

- `data/support.db` — `sqlite-vec` vector index and support case records (M5).
- `data/checkpoints-support.db` — LangGraph `SqliteSaver` checkpoints (M6).
