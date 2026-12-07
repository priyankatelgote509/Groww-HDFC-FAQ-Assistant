# Implementation Plan — Groww Mutual Fund FAQ Assistant

> Companion to [`PRD.md`](./PRD.md) and [`architecture.md`](./architecture.md).
> This document breaks the build into **phase-wise, independently demoable increments**. Each phase maps to a RAG stage or a system component from the architecture, and ends with a clear **Definition of Done (DoD)**.

| Field | Detail |
|---|---|
| **Product** | Facts-only FAQ assistant for HDFC Mutual Fund schemes |
| **Source docs** | `PRD.md`, `architecture.md` |
| **Embedding model** | `all-MiniLM-L6-v2` |
| **Vector DB** | ChromaDB |
| **LLM** | Groq — `qwen/qwen3.8-27b` |
| **Status** | Complete (Phases 0–10) |
| **Last updated** | 2026-12-07 |

---

## 0. How to Use This Plan

- Build phases **in order**; each phase depends on the previous.
- Every phase must be **runnable and verifiable on its own** before moving on.
- Check the boxes as you complete tasks.
- "Definition of Done" is the gate — do not start the next phase until it passes.
- Estimated effort is for a single developer on a demo timeline (indicative, not binding).

### Phase Map

```
Phase 0  Setup & Scaffold
   │
Phase 1  Loading ─────────────┐
Phase 2  Chunking             │  ingestion plane
Phase 3  Embedding            │  (build-time)
Phase 4  Retrieval ───────────┘
   │
Phase 5  Generation (Groq)
Phase 6  Guardrails + Response Builder
Phase 7  API Layer
Phase 8  Frontend UI
Phase 9  QA, Safety & Demo Polish
Phase 10 Demo Pass
```

### Phase Summary

| Phase | Scope | Architecture ref | Est. |
|---|---|---|---|
| 0 | Repo, env, config, health endpoint | §9, §10, §11 | 0.5 day |
| 1 | Loading (5 URLs) | §4.1 | 0.5 day |
| 2 | Chunking (section-aware) | §4.2 | 0.5 day |
| 3 | Embedding + ChromaDB seed | §4.3, §12 | 0.5 day |
| 4 | Retrieval (top-k + gate) | §4.4 | 0.5 day |
| 5 | Generation with Groq | §4.5, §8 | 1 day |
| 6 | Guardrails + Response Builder | §6, §8 | 1 day |
| 7 | API layer (`/chat`, `/welcome`, `/health`) | §11 | 0.5 day |
| 8 | Frontend chat UI | §2, §8 (PRD) | 1.5 days |
| 9 | Testing, safety, demo polish | §16, §17 | 1 day |
| 10 | Demo pass (launcher, checks, walkthrough) | §12 (PRD), §16, §17 | 0.5 day |

---

## Phase 0 — Setup & Scaffold

**Goal:** A runnable skeleton with config, dependencies, and a health check. No RAG logic yet.

### Prerequisites
- Python 3.11+, Node.js 20+
- Groq API key from https://console.groq.com/keys

### Tasks
- [x] Create repo structure exactly as `architecture.md` §10:
  ```
  groww-hdfc-faq/
  ├─ backend/app/{main.py, config.py, schemas.py, guardrails.py, response_builder.py}
  ├─ backend/app/pipeline/{loader.py, chunker.py, embedder.py, store.py, retriever.py}
  ├─ backend/app/generation/{prompts.py, generator.py}
  ├─ backend/scripts/ingest.py
  ├─ backend/tests/
  ├─ backend/requirements.txt
  ├─ frontend/
  └─ .env.example
  ```
- [x] Create `backend/requirements.txt`:
  ```
  fastapi
  uvicorn[standard]
  pydantic-settings
  requests
  beautifulsoup4
  trafilatura
  sentence-transformers
  chromadb
  groq
  pytest
  ```
- [x] Create `.env.example`:
  ```
  GROQ_API_KEY=
  GROQ_MODEL=qwen/qwen3.8-27b
  EMBEDDING_MODEL=all-MiniLM-L6-v2
  CHROMA_PATH=./chroma_store
  CHROMA_COLLECTION=hdfc_mf_faq
  TOP_K=4
  SIM_THRESHOLD=0.30
  ```
- [x] Implement `config.py` with `pydantic-settings` and the **5-URL corpus registry** (hard-coded, per PRD §5.1).
- [x] Implement `main.py` with `GET /health` returning `{status, collection_ready, corpus_count}`.
- [x] Set up Python venv and install deps.
- [x] Add `README.md` with run instructions.

### Deliverables
- FastAPI app boots; `/health` responds.
- Corpus list lives in one place (`config.CORPUS`).
- `.env` ignored by git; `.env.example` committed.

### Definition of Done
- `uvicorn app.main:app --reload` starts without error.
- `GET /health` → `200` with expected JSON.
- All 5 URLs present in `config.CORPUS` and match PRD §5.1 exactly.

---

## Phase 1 — Loading (RAG Stage 1)

**Goal:** Fetch and parse **only** the 5 approved pages into clean `Document` objects.

### Prerequisites
- Phase 0 complete.

### Tasks
- [x] Implement `pipeline/loader.py`:
  - `fetch_page(url)` using `requests` with a browser User-Agent + timeout.
  - Parse main content with `trafilatura` (fallback `BeautifulSoup`), strip nav/footer/ads/scripts.
  - **Never follow links**; only iterate `config.CORPUS`.
  - Capture `url`, `title`, `fetched_at` (UTC ISO-8601), `text`.
- [x] Implement retry with exponential backoff (e.g., 3 attempts).
- [x] Return `List[Document]` matching `architecture.md` §7.1.
- [x] Log per-URL status (ok / failed) **without** dumping full page text.
- [x] Add a small CLI check: `python -m app.pipeline.loader` prints doc count + titles.

### Deliverables
- `loader.py` + `Document` schema.
- 5 documents loaded successfully (or explicit failures logged).

### Definition of Done
- Running the loader yields **5** documents (or clearly reports which failed).
- No non-corpus URL is ever fetched (verify in logs).
- Each `Document` has non-empty `text`, `title`, `url`, `fetched_at`.
- No PII or backend screenshots involved (public pages only).

### Risks / Notes
- Groww may render content via JS; if static fetch is insufficient, use `trafilatura` on raw HTML first, and only escalate to a headless fetch if required (still only the 5 URLs).

---

## Phase 2 — Chunking (RAG Stage 2)

**Goal:** Split documents into retrieval-friendly, section-aware chunks with rich metadata.

### Prerequisites
- Phase 1 complete.

### Tasks
- [x] Implement `pipeline/chunker.py`:
  - Split by headings (`h1–h4`) so each chunk is about one topic.
  - Target **~400–600 tokens** per chunk, **~50–80 token overlap**.
  - Prepend context header to each chunk, e.g. `"HDFC ELSS Tax Saver Fund Direct Plan Growth › Lock-in"`.
- [x] Attach metadata per `architecture.md` §4.2/§7.2:
  `chunk_id, source_url, page_title, scheme, section, fetched_at`.
- [x] Derive `scheme` and `section` from the page title + nearest heading.
- [x] Add CLI: `python -m app.pipeline.chunker` prints chunk count per page and 2 sample chunks.

### Deliverables
- `chunker.py` + `Chunk` schema.
- Chunk count and samples inspectable.

### Definition of Done
- Every chunk has all required metadata fields populated.
- A known topic (e.g., "Exit Load", "Lock-in") appears as its own chunk with the right `scheme` + `section`.
- Overlap is present between adjacent chunks (spot check).
- Re-running produces stable chunk IDs (deterministic).

---

## Phase 3 — Embedding & Vector Store Seed (RAG Stage 3)

**Goal:** Embed all chunks with `all-MiniLM-L6-v2` and persist them in ChromaDB.

### Prerequisites
- Phase 2 complete.

### Tasks
- [x] Implement `pipeline/embedder.py`:
  - Load `all-MiniLM-L6-v2` once (module-level cache).
  - `embed_texts(list[str]) -> vectors` (batched).
  - `embed_query(str) -> vector` using the **same** model.
- [x] Implement `pipeline/store.py` (ChromaDB wrapper):
  - Persistent client at `CHROMA_PATH`.
  - `reset_collection()`, `upsert(chunks, vectors)`, `query(vector, k, where)`.
  - Collection name from config (`hdfc_mf_faq`).
- [x] Implement `scripts/ingest.py` end-to-end:
  Loading → Chunking → Embedding → `reset_collection()` → `upsert()`.
- [x] Write ingestion manifest (`ingest_manifest.json`): urls, chunk counts, `fetched_at`.
- [x] Add CLI run: `python -m scripts.ingest`.

### Deliverables
- Populated ChromaDB collection + `ingest_manifest.json`.
- Repeatable one-command seed.

### Definition of Done
- `scripts/ingest.py` runs clean and populates the collection.
- Collection count equals total chunk count.
- Manifest records `fetched_at` (feeds "Last updated from sources:").
- Re-running ingest is idempotent (rebuilds, no duplicates).

---

## Phase 4 — Retrieval (RAG Stage 4)

**Goal:** Given a query, return the top-k most relevant chunks with a confidence gate.

### Prerequisites
- Phase 3 complete (collection seeded).

### Tasks
- [x] Implement `pipeline/retriever.py`:
  - `retrieve(query) -> RetrievedChunk[]` using `embed_query` + `store.query`.
  - Default `k = config.TOP_K` (4).
  - Optional metadata filter when a scheme name is detected in the query.
  - Return chunk text + metadata + similarity score.
- [x] Implement confidence gate:
  - If `best_score < SIM_THRESHOLD` and query isn't a known general FAQ → flag `low_confidence=True`.
- [x] Add CLI: `python -m app.pipeline.retriever "expense ratio of HDFC Large Cap Fund"` prints top-k with scores.

### Deliverables
- `retriever.py` + `RetrievedChunk` type.
- Inspectable top-k results for sample queries.

### Definition of Done
- For 5 sample factual queries (one per scheme), the correct scheme/section chunk appears in top-k.
- Low-confidence queries are correctly flagged.
- Retrieval latency acceptable for demo (< ~1s typical on CPU).

### Sample Validation Queries
1. "Expense ratio of HDFC Large Cap Fund Direct Growth?"
2. "Exit load for HDFC Flexi Cap?"
3. "Lock-in period for HDFC ELSS Tax Saver Fund?"
4. "Minimum SIP for HDFC Mid Cap Fund?"
5. "How to download capital gains statement?"

---

## Phase 5 — Generation (RAG Stage 5)

**Goal:** Produce grounded, ≤3-sentence, facts-only answers from retrieved context using Groq.

### Prerequisites
- Phase 4 complete.
- `GROQ_API_KEY` set.

### Tasks
- [x] Implement `generation/prompts.py` with the **fixed** system + user prompt template (see `architecture.md` §8):
  - Use only provided context; no outside facts.
  - ≤3 sentences.
  - Exactly one source URL from context metadata.
  - No advice; no return computation/comparison.
  - If not in context → say it isn't in approved sources.
  - Append `Last updated from sources: <date>`.
- [x] Implement `generation/generator.py`:
  - Call Groq with `GROQ_MODEL`, low temperature (~0.1–0.2).
  - Inject retrieved chunks (text + metadata) as context.
  - Return raw answer + the chosen source.
- [x] Add retry-once on timeout/5xx.
- [x] Add CLI: `python -m app.generation.generator "<question>"` to test end-to-end retrieval + generation.

### Deliverables
- `prompts.py` + `generator.py`.
- Working retrieval→generation path on CLI.

### Definition of Done
- For the 5 validation queries, answers are factual, ≤3 sentences, and cite one approved URL.
- No performance/return claims produced.
- Grounded: answers match retrieved chunk content.
- Handles Groq failure with a safe fallback (no crash).

---

## Phase 6 — Guardrails + Response Builder

**Goal:** Enforce safety and the response contract **before** generation and **after** it.

### Prerequisites
- Phase 5 complete.

### Tasks
- [x] Implement `guardrails.py` (pre-retrieval):
  - **Advice** detection ("should I buy/sell/hold", "good fund", "will it go up") → refusal + educational link.
  - **Performance** detection ("returns", "CAGR", "profit", "compare returns") → factsheet link, no computation.
  - **PII** detection (PAN/Aadhaar patterns, phone, email, account/OTP keywords) → block, do not store.
  - **Out-of-scope entity** (non-corpus schemes/AMCs) → out-of-scope response.
  - **Greeting/meta** → welcome-style response with 3 examples.
  - Return an `Intent` enum: `fact | refusal | performance | pii_block | out_of_scope | greeting`.
- [x] Implement `response_builder.py` (post-generation):
  - Enforce ≤3 sentences (trim safely).
  - Ensure exactly **one** URL present and it belongs to `config.CORPUS`.
  - Ensure `last_updated_from_sources` present.
  - Append disclaimer: "Facts-only. No investment advice."
  - On any violation → safe fallback using top chunk's source link.
- [x] Define refusal templates (polite, facts-only, with educational link).
- [x] Unit-test guardrails + builder (see Phase 9, but smoke test here).

### Deliverables
- `guardrails.py`, `response_builder.py`, refusal templates.
- Deterministic response shape per `architecture.md` §7.4.

### Definition of Done
- "Should I buy HDFC Flexi Cap?" → polite refusal + educational link, **no** recommendation.
- "What returns will I get?" → factsheet link, **no** computed claim.
- PAN/phone/email input → blocked, not stored.
- A non-corpus scheme → "not in approved sources".
- Every factual response has exactly one approved citation + timestamp + disclaimer.

---

## Phase 7 — API Layer

**Goal:** Expose the full pipeline over HTTP with a clean contract.

### Prerequisites
- Phase 6 complete.

### Tasks
- [x] Define `schemas.py`:
  - `ChatRequest { message, session_id? }`
  - `ChatResponse { answer, citation{title,url}, last_updated_from_sources, type, disclaimer }`
- [x] Implement `POST /chat` in `main.py`:
  - Validate request (length limits; reject empty).
  - Run guardrail → route (refusal / out-of-scope / PII) or retrieval→generation→builder.
  - Return `ChatResponse` per `architecture.md` §7.4.
  - Do **not** log message bodies (privacy).
- [x] Implement `GET /welcome`:
  - Welcome line, 3 example questions, disclaimer.
- [x] Harden `GET /health`:
  - Include ChromaDB collection status + manifest freshness.
- [x] Add CORS for the frontend origin.
- [x] Add structured logs: stage, latency, top score, response `type` — no question text.

### Deliverables
- Working `/chat`, `/welcome`, `/health`.
- Stable JSON contract consumed by the UI.

### Definition of Done
- `POST /chat` returns valid `ChatResponse` for: factual, advice, performance, PII, out-of-scope, greeting.
- Response `type` is correct in each case.
- No PII or raw question text appears in logs.
- `/health` reflects collection readiness and `fetched_at`.

---

## Phase 8 — Frontend UI

**Goal:** A polished, Groww-grade chat UI matching PRD §8.

### Prerequisites
- Phase 7 complete (API running).

### Tasks
- [x] Scaffold `frontend/` (Next.js + React + Tailwind).
- [x] Build layout: **answers area on top, input box fixed at bottom** (Claude/ChatGPT style).
- [x] **Welcome state:** welcome line + **3 clickable example questions** + note "Facts-only. No investment advice."
- [x] Chat components: `ChatWindow`, `MessageBubble`, `InputBox`, `WelcomeCard`, `CitationLink`, `Disclaimer`.
- [x] Render answers with:
  - ≤3-sentence text.
  - Exactly one visible **source link** (clickable).
  - "Last updated from sources: <date>" line.
- [x] Persistent disclaimer snippet in the UI.
- [x] Wire `lib/api.ts` → `POST /chat`, `GET /welcome`.
- [x] Loading/typing indicator; disable send while in flight.
- [x] Clicking an example question populates the input and submits.
- [x] Responsive + accessible (contrast, keyboard, focus states).
- [x] Visual polish: Groww-like palette, clean typography, rounded cards.

### Deliverables
- Running frontend connected to the API.
- All welcome + answer states implemented.

### Definition of Done
- On load: welcome line, 3 examples, disclaimer visible.
- Asking a question shows a cited answer with timestamp.
- Advice question shows a polite refusal with educational link.
- Input box stays at bottom; answers render above.
- Layout works on desktop + mobile; keyboard usable.
- Visual quality reads as a real Groww product, not a toy.

---

## Phase 9 — QA, Safety & Demo Polish

**Goal:** Validate everything against PRD success metrics and make the demo reliable.

### Prerequisites
- Phases 0–8 complete.

### Tasks
- [x] **Test suite** (`backend/tests/`):
  - Ingestion: only 5 URLs; metadata complete; collection populated.
  - Retrieval: expected chunk in top-k for sample queries.
  - Guardrails: advice / performance / PII / out-of-scope suites.
  - Response contract: one approved citation, ≤3 sentences, timestamp, disclaimer.
  - Privacy: PII never persisted/logged.
  - End-to-end: 3 welcome examples + refusal + out-of-scope.
- [x] **Sample Q&A eval set:** build a small golden set; measure grounded accuracy (target ≥90%).
- [x] Verify PRD success metrics:
  - Citation present: 100% of factual answers.
  - ≤3 sentences: ≥95%.
  - Advice refusals: 100%.
  - PII accepted/stored: 0.
  - Out-of-corpus hallucination: ~0%.
- [x] Fix edge cases found (ambiguous queries, low confidence, LLM downtime).
- [x] Write `README.md`: setup, ingest, run backend, run frontend, env vars, demo script.
- [x] Final demo walkthrough: welcome → factual → refusal → performance → out-of-scope.

### Deliverables
- Passing test suite.
- `README.md` + demo script.
- Metrics validated.

### Definition of Done
- All tests pass.
- Success metrics met or deviations documented.
- Fresh clone → ingest → run backend → run frontend works end-to-end.
- Demo runs without manual intervention.

---

## Phase 10 — Demo Pass

**Goal:** Make the demo reproducible in one command and prove it end to end, so a presenter never debugs live.

### Prerequisites
- Phases 0–9 complete (all metrics validated).

### Tasks
- [x] **One-command launcher** (`scripts/demo.ps1`): checks `.env` and the vector store (runs ingestion if missing), starts backend + frontend on the demo ports, waits for `/health` and the embedding warm-up, runs the automated demo pass, opens the UI, and stops both servers on exit.
- [x] **Stop helper** (`scripts/stop-demo.ps1`): frees ports 8000/3000 and their child processes.
- [x] **Automated demo pass** (`backend/scripts/demo_check.py`): drives the live API through health → welcome → 3 examples → advice → performance → out-of-scope → PII → greeting, asserting the response contract on every step (approved citation, ≤3 sentences, freshness date, disclaimer, no return claims, no PII echo).
- [x] **Demo script** (`DEMO.md`): talk track, expected output per step, timing, and troubleshooting.
- [x] **Tests** (`backend/tests/test_demo_check.py`): validator coverage and failure paths (missing citation, unapproved URL, PII echo, transport/HTTP errors).
- [x] **Docs:** README status/setup updated; `.demo/` logs git-ignored.
- [x] **Rehearsal:** launcher + automated pass green on a cold start, and the UI walkthrough matches `DEMO.md`.

### Deliverables
- `scripts/demo.ps1`, `scripts/stop-demo.ps1`, `backend/scripts/demo_check.py`, `DEMO.md`.
- A recorded pass of the automated demo check.

### Definition of Done
- `.\scripts\demo.ps1` brings up both servers and the automated pass is green from a fresh terminal.
- The `DEMO.md` walkthrough matches live behaviour with no console errors.
- A presenter can run the whole demo without editing code.

---

## Cross-Phase Engineering Standards

- **Interfaces first:** each stage exposes a small function/class; keep them swappable.
- **Config over constants:** URLs, models, `TOP_K`, `SIM_THRESHOLD` live in `config.py`/`.env`.
- **No secrets in code:** only `.env`.
- **Privacy by default:** never log question bodies or PII.
- **Determinism:** stable chunk IDs; low LLM temperature.
- **Graceful degradation:** every stage has a fallback; no crash on bad input.
- **One citation discipline:** enforced in `response_builder.py`, not trusted to the LLM.

---

## Definition of Done — Overall (Demo Complete)

The project is demo-complete when, from a clean checkout:

1. `scripts/ingest.py` seeds ChromaDB from exactly the 5 approved URLs.
2. `uvicorn` serves `/chat`, `/welcome`, `/health`.
3. The frontend shows the welcome state and answers questions with **one citation**, **≤3 sentences**, **timestamp**, and the **disclaimer**.
4. Advice / performance / PII / out-of-scope inputs are handled per PRD §9.
5. All Phase 9 tests pass and success metrics are validated.

---

## Traceability

| Phase | PRD | Architecture |
|---|---|---|
| 0 | §13 Phase 0 | §9, §10, §11 |
| 1 | §5.1, §13 Phase 1 | §4.1, §12 |
| 2 | §7, §13 Phase 2 | §4.2, §7.2 |
| 3 | §7.1, §13 Phase 3 | §4.3, §12 |
| 4 | §7, §13 Phase 4 | §4.4 |
| 5 | §7.1, §9, §13 Phase 5 | §4.5, §8 |
| 6 | §6 FR-3/4/5/9/10/11, §9 | §6, §8, §13 |
| 7 | §6 FR-1/7, §13 | §11, §7.3, §7.4 |
| 8 | §8 UI/UX, §13 Phase 6 | §2, §10 |
| 9 | §12 metrics, §13 Phase 7 | §14, §15, §16, §17 |
| 10 | §13 Phase 7, §12 | §16, §17 |
