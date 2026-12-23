# 🤖 Models

All models come from Google Gemini. Model IDs are set in `src/travel_a2a/models.json`, which is the source of truth; this page explains each role.

| Role | Model ID | Stage | Used in |
| --- | --- | --- | --- |
| 💬 Chat | `gemini-3.5-flash-lite` | Stable | Bookings and Support agents (tool calls & final replies) |
| 🧭 Routing | `gemini-decision-2` | Preview | Host Agent (skill routing) |
| 🔍 Embeddings | `gemini-embedding-2` | Stable (GA) | Support Agent (similar case search) |

## 💬 Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`)

- **What it does:** A fast, low-cost multimodal generative model designed for high-throughput agentic workflows, tool calling, and structured outputs.
- **Why & where it's used:** Powers tool-argument generation and final user-facing replies in the Travel & Bookings and Support agents, where low latency and reliable function calling matter most. The Host passes specialist replies through unchanged, so it does not use this model.
- **Key specs:** 1,048,576 input token limit, 65,536 output token limit; supports function calling, structured outputs, and thinking.
- **Official docs:** [Gemini 3.5 Flash-Lite — Google AI Studio](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite)

## 🧭 Gemini Decision 2 (`gemini-decision-2`)

- **What it does:** A specialized decision model for the Decisions API that evaluates structured yes/no (`noul`), single-select (`choice`), and rubric (`score`) questions in a single pass with zero generated text tokens.
- **Why & where it's used:** Powers request routing in the Host Agent. One `choice` question picks a discovered skill, or `other` for out-of-scope questions, avoiding brittle text parsing and extra output latency.
- **Key specs:** 262,144 input token limit, 0 output tokens; evaluates up to 1,000 typed questions per request and returns calibrated probabilities.
- **Official docs:** [Gemini Decision 2](https://aistudio.google.com/docs/models/gemini-decision-2) · [Decisions API](https://aistudio.google.com/docs/decisions-api)

## 🔍 Gemini Embedding 2 (`gemini-embedding-2`)

- **What it does:** A multimodal embedding model that maps text, images, video, audio, and PDFs into a unified vector space for semantic search and retrieval.
- **Why & where it's used:** Powers semantic similarity search in the Support Agent so incoming traveler complaints match past resolved support cases in `sqlite-vec` or `pgvector` by meaning rather than exact keywords. The Support Agent uses 768-dimension vectors.
- **Key specs:** 8,192 input token limit; outputs 3,072-dimensional vectors by default with flexible `output_dimensionality` (128–3,072; recommended 768, 1,536, or 3,072).
- **Official docs:** [Gemini Embedding 2 — Google AI Studio](https://aistudio.google.com/docs/models/gemini-embedding-2)
