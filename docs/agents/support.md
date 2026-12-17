# 🛟 Support Agent

Resolves travel support issues by searching past resolved cases by meaning using `sqlite-vec` and Gemini Embedding 2.

> ⏳ **Status:** Planned.

## 🎯 Responsibilities

- Embed and index synthetic resolved support cases in `sqlite-vec`.
- Search past cases by semantic similarity and propose a resolution.
- Pause with `interrupt()` for explicit confirmation before issuing any credit or refund.
- Expose capabilities over A2A on port `9002`.

## 🗄️ Storage

- `data/support.db` — `sqlite-vec` vector index and support case records.
- `data/checkpoints-support.db` — LangGraph `SqliteSaver` checkpoints.
