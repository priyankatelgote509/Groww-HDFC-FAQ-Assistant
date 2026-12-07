# Architecture — Groww Mutual Fund FAQ Assistant (HDFC Mutual Fund)

> Companion document to [`PRD.md`](./PRD.md). This file describes **how** the system is built: components, data flow, the staged RAG pipeline, interfaces, storage, and deployment.

| Field | Detail |
|---|---|
| **Product** | Facts-only FAQ assistant for HDFC Mutual Fund schemes |
| **Type** | RAG-based demo prototype |
| **Embedding model** | `all-MiniLM-L6-v2` |
| **Vector DB** | ChromaDB |
| **LLM provider / model** | Groq — `qwen/qwen3.8-27b` |
| **Status** | Draft |
| **Last updated** | 2026-12-06 |

---

## 1. Architectural Goals

1. **Explicit RAG stages.** Loading, Chunking, Embedding, and Retrieval are separate, individually demonstrable modules (one per implementation phase, per PRD §13).
2. **Grounded answers only.** Generation is strictly constrained to retrieved corpus content.
3. **One citation per answer.** Every factual answer resolves to exactly one approved source URL.
4. **Safe by construction.** Advice, performance claims, PII, and out-of-corpus questions are handled by explicit guardrails — not left to the LLM's discretion.
5. **Swappable parts.** Each stage sits behind a small interface so it can be replaced without touching the rest.
6. **Demo-grade simplicity.** No auth, no database beyond the vector store, minimal moving parts.

---

## 2. High-Level Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                            CLIENT (Browser)                            │
│   Groww-style chat UI · welcome + 3 examples · bottom input box        │
│   Persistent disclaimer: "Facts-only. No investment advice."           │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTPS / JSON (question, session)
                                    ▼
┌──────────────────────────────────────────────────────────────────────┐
│                        APPLICATION (API server)                       │
│                                                                        │
│  ┌────────────┐   ┌──────────────┐   ┌───────────────┐   ┌──────────┐  │
│  │  Guardrail │──▶│  Retrieval   │──▶│  Generation   │──▶│ Response │  │
│  │  (intent)  │   │  (top-k)     │   │  (Groq LLM)   │   │  Builder │  │
│  └─────┬──────┘   └──────┬───────┘   └───────┬───────┘   └────┬─────┘  │
│        │ advice/out-of   │ ChromaDB          │ grounded       │ cite + │
│        │ scope → refuse  │ query             │ answer         │ stamp  │
│        ▼                 ▼                   ▼                ▼        │
│   Refusal handler   ┌─────────────┐    ┌──────────────┐   Final answer  │
│   + edu link        │  ChromaDB   │    │  Groq API    │                 │
│                     │  (vectors)  │    │ qwen3.8-27b  │                 │
│                     └──────┬──────┘    └──────────────┘                 │
└────────────────────────────┼───────────────────────────────────────────┘
                             │ read/write
                             ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    OFFLINE INGESTION PIPELINE (build-time)            │
│                                                                        │
│  Approved URLs ─▶ [1] Loading ─▶ [2] Chunking ─▶ [3] Embedding ─▶ DB  │
│                   (5 pages)      (sections)     all-MiniLM-L6-v2       │
└──────────────────────────────────────────────────────────────────────┘
```

The system has **two planes**:

- **Offline ingestion plane** — runs at build/seed time: Loading → Chunking → Embedding → store in ChromaDB.
- **Online query plane** — runs per user request: Guardrail → Retrieval → Generation → Response building.

---

## 3. Component Breakdown

| # | Component | Responsibility | Tech |
|---|---|---|---|
| C1 | **Web UI** | Chat layout, welcome state, example questions, disclaimer, citation rendering. | Next.js/React (or Vite + React), Tailwind CSS |
| C2 | **API Server** | Single `/chat` endpoint, request validation, orchestration, response contract. | FastAPI (Python) — keeps Python-based RAG in one process |
| C3 | **Guardrail / Intent Classifier** | Detect advice, performance, PII, and out-of-scope queries before retrieval. | Rule-based + lightweight LLM classification |
| C4 | **Loader** | Fetch and parse only the 5 approved pages. | `requests` + `BeautifulSoup` / `trafilatura` |
| C5 | **Chunker** | Split page content into retrieval-friendly, section-aware chunks. | Python (custom, heading-based) |
| C6 | **Embedder** | Convert chunks and queries to vectors. | `sentence-transformers` — `all-MiniLM-L6-v2` |
| C7 | **Vector Store** | Persist vectors + metadata; top-k similarity search. | ChromaDB (persistent, local) |
| C8 | **Retriever** | Embed query, fetch top-k chunks, apply metadata filters. | ChromaDB `query()` |
| C9 | **Generator** | Produce ≤3-sentence, grounded, facts-only answer. | Groq — `qwen/qwen3.8-27b` |
| C10 | **Response Builder** | Enforce citation, sentence limit, "Last updated from sources:" stamp, disclaimer. | Python |
| C11 | **Config / Corpus Registry** | The approved URL list, model IDs, prompts, thresholds. | `config.py` / `.env` |

---

## 4. The Staged RAG Pipeline

Each stage is a **separate module and a separate implementation phase** (maps to PRD §13).

### 4.1 Stage 1 — Loading

- **Input:** the fixed 5-URL corpus (PRD §5.1).
- **Behavior:**
  - Fetch each URL with a browser-like User-Agent and a timeout.
  - Parse the main content; strip nav, footer, ads, scripts.
  - **Do not follow internal links.** Only the 5 URLs are ever fetched.
  - Capture `url`, `page_title`, `fetched_at` timestamp.
- **Output:** list of `Document { url, title, fetched_at, text }`.
- **Failure handling:** retry with backoff; on permanent failure, mark page as unavailable and surface in logs — do not silently drop.

### 4.2 Stage 2 — Chunking

- **Strategy (agent's choice, recommended):** **section-aware / heading-based chunking** with overlap.
  - Split by headings (`h1–h4`) so a chunk stays semantically about one topic (e.g., "Exit Load").
  - Target chunk size ~400–600 tokens, overlap ~50–80 tokens.
  - Prepend the scheme/page context to each chunk header (e.g., `"HDFC ELSS Tax Saver Fund Direct Plan Growth › Lock-in"`) so retrieval is unambiguous.
- **Metadata attached to every chunk:**
  ```json
  {
    "chunk_id": "elss-lockin-003",
    "source_url": "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    "page_title": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    "scheme": "HDFC ELSS Tax Saver Fund",
    "section": "Lock-in",
    "fetched_at": "2026-12-06T10:00:00Z"
  }
  ```
- **Output:** `Chunk { chunk_id, text, metadata }[]`.

### 4.3 Stage 3 — Embedding

- **Model:** `all-MiniLM-L6-v2` (384-dim).
- Embed each chunk's `text` (with context header).
- Batch embedding for throughput; cache model at process start.
- **Output:** vectors written to ChromaDB collection `hdfc_mf_faq` with metadata.

### 4.4 Stage 4 — Retrieval

- Embed the user query with the **same** model.
- Query ChromaDB for `top_k` (default `k=4`) nearest chunks by cosine similarity.
- Optional metadata filter when the query names a scheme (e.g., restrict to `scheme = HDFC ELSS Tax Saver Fund`).
- **Confidence gate:** if the best similarity is below threshold (e.g., `< 0.30`) **and** the question isn't a known general FAQ (like statement download), route to the out-of-scope response instead of generating.
- **Output:** ranked `RetrievedChunk[]` with scores.

### 4.5 Stage 5 — Generation

- Build a constrained prompt containing **only** the retrieved chunks + strict rules.
- Call Groq (`qwen/qwen3.8-27b`) with low temperature.
- Post-process to enforce: ≤3 sentences, exactly one citation, "Last updated from sources: <date>".

---

## 5. Online Request Flow (Sequence)

```
User            UI              API            Guardrail      Retriever     ChromaDB     Groq        Builder
 │  ask question  │               │                 │             │            │          │            │
 │───────────────▶│── POST /chat ▶│                 │             │            │          │            │
 │                │               │─ classify ─────▶│             │            │          │            │
 │                │               │◀─ intent ───────│             │            │          │            │
 │                │               │                                 │            │          │            │
 │                │         [advice / performance / PII / out-of-scope?]                     │            │
 │                │               │─── yes ──────────────────────────────────▶ refusal path ───────────▶│
 │                │               │─── no ── embed query ──────────▶│            │          │            │
 │                │               │                                 │─ top-k ───▶│          │            │
 │                │               │                                 │◀─ chunks ──│          │            │
 │                │               │─ grounded prompt ────────────────────────────────────▶│            │
 │                │               │◀──────────────────── answer ─────────────────────────│            │
 │                │               │─ enforce citation + ≤3 sentences + stamp ──────────────────────────▶│
 │                │◀── JSON ──────│                                                         │            │
 │◀── rendered ───│               │                                                         │            │
```

---

## 6. Guardrail Design

Guardrails run **before** retrieval/generation, so refusals never depend on the LLM behaving.

| Category | Trigger examples | Action |
|---|---|---|
| **Advice** | "should I buy/sell/hold", "is this a good fund", "will it go up" | Polite facts-only refusal + educational link (PRD §9). |
| **Performance** | "returns", "CAGR", "how much will I earn", "compare returns" | Refuse computation; link to official factsheet. |
| **PII** | PAN/Aadhaar patterns, 10-digit phone, email regex, account/OTP keywords | Do **not** accept or store; respond with a privacy-safe message. |
| **Out-of-scope entity** | Schemes/AMCs not in the 5-page corpus | "Not in approved sources" response. |
| **Greeting/meta** | "hi", "what can you do" | Welcome-style response with examples. |

- Implemented as: fast regex/keyword checks → optional LLM intent classification for ambiguous cases.
- Any refusal still respects the tone and citation rules.

---

## 7. Data Models

### 7.1 Corpus Document (ingestion)
```json
{
  "url": "string",
  "title": "string",
  "fetched_at": "ISO-8601",
  "text": "string"
}
```

### 7.2 Chunk (ingestion + stored metadata)
```json
{
  "chunk_id": "string",
  "text": "string",
  "source_url": "string",
  "page_title": "string",
  "scheme": "string",
  "section": "string",
  "fetched_at": "ISO-8601"
}
```

### 7.3 Chat Request
```json
{ "message": "string", "session_id": "string|null" }
```

### 7.4 Chat Response
```json
{
  "answer": "string (≤3 sentences)",
  "citation": {
    "title": "string",
    "url": "string"
  },
  "last_updated_from_sources": "YYYY-MM-DD",
  "type": "fact | refusal | out_of_scope | pii_block",
  "disclaimer": "Facts-only. No investment advice."
}
```

> `session_id` exists only for UI continuity; the server does not persist PII or conversation content beyond the active request.

---

## 8. Prompt & Response Contract

The generator prompt is a fixed template with hard rules:

- Use **only** the provided context; never add outside facts.
- Answer in **≤ 3 sentences**.
- Include **exactly one** source URL, taken from the context metadata.
- Never give advice, never compute/compare returns.
- If context does not contain the answer, say it isn't in the approved sources.
- Append `Last updated from sources: <fetched_at date>`.

**Response Builder enforces** (defense in depth, not trust in the model):

1. Sentence count ≤ 3 (trim if needed).
2. Exactly one URL present and it belongs to the approved corpus.
3. `last_updated_from_sources` present.
4. Disclaimer appended.
5. If any check fails → safe fallback response with the top chunk's source link.

---

## 9. Technology Stack

| Layer | Choice | Notes |
|---|---|---|
| UI | Next.js + React + Tailwind | Claude/ChatGPT-style layout |
| API | FastAPI + Uvicorn | Single `/chat` + `/health` + `/welcome` |
| Orchestration | Python 3.11 | Shared process with RAG modules |
| Loading | `requests`, `BeautifulSoup4`/`trafilatura` | 5 URLs only |
| Embeddings | `sentence-transformers` (`all-MiniLM-L6-v2`) | CPU-friendly |
| Vector DB | ChromaDB (persistent client) | Local `./chroma_store` |
| LLM | Groq SDK — `qwen/qwen3.8-27b` | Key via `GROQ_API_KEY` |
| Config | `pydantic-settings` + `.env` | No secrets in code |

---

## 10. Proposed Repository Layout

```
groww-hdfc-faq/
├─ PRD.md
├─ architecture.md
├─ README.md
├─ .env.example
├─ backend/
│  ├─ app/
│  │  ├─ main.py                # FastAPI app, /chat, /welcome, /health
│  │  ├─ config.py              # corpus registry, models, thresholds
│  │  ├─ schemas.py             # request/response models
│  │  ├─ guardrails.py          # advice / performance / PII / scope
│  │  ├─ pipeline/
│  │  │  ├─ loader.py           # Stage 1: Loading
│  │  │  ├─ chunker.py          # Stage 2: Chunking
│  │  │  ├─ embedder.py         # Stage 3: Embedding
│  │  │  ├─ store.py            # ChromaDB wrapper
│  │  │  └─ retriever.py        # Stage 4: Retrieval
│  │  ├─ generation/
│  │  │  ├─ prompts.py          # fixed templates
│  │  │  └─ generator.py        # Stage 5: Groq generation
│  │  └─ response_builder.py    # citation + length + stamp enforcement
│  ├─ scripts/
│  │  └─ ingest.py              # runs Loading→Chunking→Embedding→store
│  ├─ tests/
│  └─ requirements.txt
└─ frontend/
   ├─ app/page.tsx              # chat screen
   ├─ components/               # ChatWindow, Message, InputBox, WelcomeCard
   ├─ lib/api.ts                # calls /chat
   └─ package.json
```

---

## 11. API Design

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/welcome` | Welcome line, 3 example questions, disclaimer. |
| `POST` | `/chat` | Ask a question; returns cited answer or refusal. |
| `GET` | `/health` | Liveness + ChromaDB collection status + corpus freshness. |

**`POST /chat`** — request/response per §7.3/§7.4. Stateless; safe to retry.

---

## 12. Ingestion Pipeline (Offline)

```
scripts/ingest.py
  1. Load config.CORPUS (5 URLs)
  2. Stage 1: fetch + parse each page
  3. Stage 2: chunk (section-aware + overlap) + attach metadata
  4. Stage 3: embed with all-MiniLM-L6-v2
  5. Reset/create ChromaDB collection `hdfc_mf_faq`
  6. Upsert chunks + metadata
  7. Write ingestion manifest (urls, chunk counts, fetched_at)
```

- **Idempotent:** re-running rebuilds the collection from scratch.
- **Freshness:** the manifest's `fetched_at` feeds "Last updated from sources:".
- Run at build time / on demand — **not** on every user request.

---

## 13. Privacy, Safety & Compliance (Architecture-Level)

| Rule | How the architecture enforces it |
|---|---|
| Public sources only | Loader hard-codes the 5 URLs; no link-following; no third-party domains. |
| No PII | Guardrail blocks PII patterns; server does not log/store message bodies; no user DB. |
| No performance claims | Guardrail routes returns questions to factsheet link; generator prompt forbids computation. |
| One citation per answer | Response Builder validates exactly one approved URL; otherwise safe fallback. |
| ≤3 sentences + timestamp | Response Builder enforces post-generation. |
| No advice | Pre-retrieval advice classifier + refusal template. |

- Secrets only via environment variables; `.env` excluded from VCS.
- No analytics/tracking of chat content in the demo.

---

## 14. Non-Functional Considerations

- **Latency:** embeddings on CPU; `top_k=4`; low-temperature short generation → typical < ~5s.
- **Scalability:** single-process demo; ChromaDB local. Designed to be swapped for a hosted vector DB later.
- **Reliability:** retries on load; graceful fallbacks for low-confidence retrieval and LLM errors.
- **Observability:** structured logs (stage, latency, top score, response type) **without** storing question text; ingestion manifest for freshness.
- **Maintainability:** each stage behind an interface; prompts centralized in `prompts.py`.

---

## 15. Error Handling & Fallbacks

| Scenario | Behavior |
|---|---|
| Page fetch fails at ingestion | Retry w/ backoff; mark unavailable; log; exclude from index. |
| Low retrieval confidence | Out-of-scope response with closest approved source or general link. |
| Groq timeout / 5xx | Retry once, then safe fallback (facts from top chunk, no LLM). |
| Model violates rules | Response Builder trims/repairs; else safe fallback. |
| PII detected | Block input, return privacy-safe message, do not store. |
| Empty/ambiguous query | Prompt user with the 3 example questions. |

---

## 16. Testing Strategy

- **Ingestion tests:** only 5 URLs fetched; chunk metadata complete; collection populated.
- **Retrieval tests:** known question → expected scheme/section chunk in top-k.
- **Guardrail tests:** advice, performance, PII, out-of-scope suites all refuse correctly.
- **Generation contract tests:** citation present & approved, ≤3 sentences, timestamp present.
- **End-to-end:** the 3 welcome examples + refusal + out-of-scope produce valid responses.
- **Privacy test:** PII inputs never persist/log.

---

## 17. Deployment (Demo)

- **Backend:** FastAPI served by Uvicorn (local or a single container). Env: `GROQ_API_KEY`, `CHROMA_PATH`, `TOP_K`, `SIM_THRESHOLD`.
- **Frontend:** Next.js dev/prod build, calling the API base URL.
- **Vector store:** persistent `./chroma_store`, seeded by `scripts/ingest.py` before first run.
- **No auth / no user DB** — appropriate for a demo; documented as out of scope.

---

## 18. Traceability to PRD

| PRD item | Architecture location |
|---|---|
| §5.1 Corpus (5 pages) | §4.1 Loading, §10 `config.CORPUS`, §12 ingestion |
| §7 RAG stages | §4 Stages 1–5, §10 `pipeline/` |
| §7.1 Fixed tech | §9 Stack |
| §6 FR-1…FR-11 | §5 flow, §6 guardrails, §8 response contract, §11 API |
| §8 UI/UX | §2 client, §10 `frontend/` |
| §9 Safety rules | §6, §8, §13 |
| §10 NFRs | §14, §15 |
| §11 User stories | §16 tests |
| §13 Phases | §4 (stage-per-phase), §12, §17 |

---

## 19. Open Architecture Decisions

1. **Chunk size/overlap** final values after trial on the 5 pages.
2. **Similarity threshold** for the confidence gate (start 0.30, tune on sample set).
3. **Guardrail approach:** regex-only vs. regex + LLM classifier (latency trade-off).
4. **Single process vs. split services** — start single FastAPI process for the demo.
5. **Facts-only fallback** when Groq is down — static answer from top chunk vs. hard error.
