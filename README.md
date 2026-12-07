# Groww HDFC Mutual Fund FAQ Assistant

A **facts-only** FAQ assistant for HDFC Mutual Fund schemes, built as a RAG
demo. It answers factual questions (expense ratio, exit load, minimum SIP,
ELSS lock-in, riskometer, benchmark, statement downloads) using only five
approved Groww pages, always with one source citation and no investment advice.

- Product spec: [`PRD.md`](./PRD.md)
- System design: [`architecture.md`](./architecture.md)
- Build plan: [`Implementation.md`](./Implementation.md)

## Status

| Phase | Scope | State |
|---|---|---|
| 0 | Setup & scaffold, config, `/health` | ✅ Done |
| 1 | Loading (5 approved URLs) | ✅ Done |
| 2 | Chunking | ✅ Done |
| 3 | Embedding + ChromaDB seed | ✅ Done |
| 4 | Retrieval | ✅ Done |
| 5 | Generation (Groq) | ✅ Done |
| 6 | Guardrails + response builder | ✅ Done |
| 7 | API layer (`/chat`, `/welcome`) | ✅ Done |
| 8 | Frontend UI | ✅ Done |
| 9 | QA, safety, demo polish | ✅ Done |
| 10 | Demo pass (launcher, checks, walkthrough) | ✅ Done |

## Repository layout

```
.
├─ PRD.md
├─ architecture.md
├─ Implementation.md
├─ DEMO.md
├─ .env.example
├─ scripts/
│  ├─ demo.ps1              # Phase 10 one-command launcher
│  └─ stop-demo.ps1         # Phase 10 stop helper
├─ backend/
│  ├─ app/
│  │  ├─ main.py            # FastAPI app, /chat, /welcome, /health
│  │  ├─ config.py          # settings + approved CORPUS (5 URLs)
│  │  ├─ schemas.py         # request/response models
│  │  ├─ guardrails.py      # Phase 6
│  │  ├─ response_builder.py# Phase 6
│  │  ├─ pipeline/          # loader, chunker, embedder, store, retriever
│  │  └─ generation/        # prompts, generator
│  ├─ scripts/ingest.py     # Phases 1–3
│  ├─ scripts/evaluate.py   # Phase 9 golden-set evaluation
│  ├─ scripts/golden_set.py # Phase 9 golden Q&A set
│  ├─ scripts/demo_check.py # Phase 10 live demo pass
│  ├─ tests/
│  ├─ requirements.txt
│  └─ pytest.ini
└─ frontend/                # Next.js + React + Tailwind chat UI
   ├─ app/                  # layout, page (chat state), global styles
   ├─ components/           # ChatWindow, MessageBubble, InputBox, WelcomeCard, …
   └─ lib/                  # api.ts (GET /welcome, POST /chat), types.ts, clipboard.ts
```

## Setup

Requires **Python 3.11+** and **Node.js 20+** (for the frontend).

```powershell
# from the project root
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

> The full requirements include `sentence-transformers` and `chromadb`, which are
> large. They are only needed from Phase 3 onward. For Phase 0 you can install a
> minimal set:
> `pip install fastapi "uvicorn[standard]" pydantic-settings httpx pytest`

## Configuration

```powershell
Copy-Item .env.example .env
# then edit .env and set GROQ_API_KEY
```

`.env` is git-ignored; `.env.example` is committed.

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | – | Groq API key (https://console.groq.com/keys) |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | Generation model |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Embedding model |
| `CHROMA_PATH` | `./chroma_store` | ChromaDB persistence dir |
| `CHROMA_COLLECTION` | `hdfc_mf_faq` | Collection name |
| `TOP_K` | `4` | Retrieved chunks per query |
| `SIM_THRESHOLD` | `0.30` | Confidence gate |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | CORS origin |
| `WARMUP_ON_START` | `true` | Preload the embedding model on startup |

## Run the backend

```powershell
cd backend
uvicorn app.main:app --reload
```

- Health: http://127.0.0.1:8000/health
- Welcome: http://127.0.0.1:8000/welcome
- API docs: http://127.0.0.1:8000/docs

`GET /health` returns collection readiness and ingestion-manifest freshness:

```json
{
  "status": "ok",
  "collection_ready": true,
  "corpus_count": 5,
  "collection_count": 115,
  "fetched_at": "2026-12-06T18:26:37+00:00",
  "manifest_generated_at": "2026-12-06T18:27:07+00:00"
}
```

## API (Phase 7)

`GET /welcome` — welcome line, 3 example questions, disclaimer.

`POST /chat` — body `{ "message": "...", "session_id": null }`:

```json
{
  "answer": "Expense ratio: 1.0%",
  "citation": {
    "title": "HDFC Large Cap Fund Direct Growth - NAV, Mutual Fund Performance & Portfolio",
    "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
  },
  "last_updated_from_sources": "2026-12-06",
  "type": "fact",
  "disclaimer": "Facts-only. No investment advice."
}
```

- `message` is required, non-blank, and capped at 1000 characters (`422` otherwise).
- The route runs **guardrails → retrieval → generation → response builder**; guardrail
  intents (`refusal`, `performance`, `pii_block`, `out_of_scope`, `greeting`) return
  without touching the LLM.
- Low-confidence retrieval and the known statement-download gap return
  `type: "out_of_scope"` with “not in approved sources”.
- CORS is enabled for `FRONTEND_ORIGIN` (default `http://localhost:3000`).
- Structured logs record `intent`, `type`, `latency_ms`, `top_score`, and
  `fallback` — **never** the message body.

## Run the frontend (Phase 8)

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 while the backend is running on
`http://localhost:8000`. The UI calls `GET /welcome` on load and `POST /chat`
for every question.

- Welcome state: welcome line, 3 clickable example questions, disclaimer.
- Answers: one source link + `Last updated from sources: <date>`.
- Refusals/performance replies show a **Learn more** link instead of a source.
- Composer is anchored at the bottom; `Enter` sends, `Shift+Enter` adds a line.
- Send is disabled while a request is in flight (typing indicator shown).
- Each answer has a **Copy** button (with a legacy clipboard fallback).
- The welcome state falls back to local defaults if the backend is unreachable.

To use a different API host, copy `frontend/.env.local.example` to
`frontend/.env.local` and set `NEXT_PUBLIC_API_BASE_URL`.

## Tests

```powershell
cd backend
pytest
```

Current suite: **166 tests** covering loading, chunking, embedding/store,
ingestion, retrieval, generation, guardrails, the response contract, the API,
the Phase 9 golden set / end-to-end cases, and the Phase 10 demo checker.

## Evaluation (Phase 9)

After seeding the store, run the golden Q&A evaluation:

```powershell
cd backend
python -m scripts.evaluate
```

It writes `eval_report.json` at the project root and checks the PRD targets:

| Metric | Target | Latest run |
|---|---|---|
| Retrieval accuracy (expected scheme + section in top-k) | ≥ 90% | **100%** (14/14) |
| Expected value found in the retrieved chunk | – | **100%** (14/14) |
| Citation present and approved | 100% | **100%** (14/14) |
| Answer ≤ 3 sentences | ≥ 95% | **100%** (14/14) |
| Freshness date present | – | **100%** (14/14) |
| Disclaimer present | – | **100%** (14/14) |
| Guardrail accuracy (advice/performance/PII/scope/greeting) | 100% | **100%** (10/10) |
| Out-of-corpus hallucinations | 0 | **0** |

The evaluation builds fact answers deterministically from the retrieved chunk
(no LLM call), so the numbers are reproducible offline. Use `--strict` to exit
non-zero if a target is missed.

## Demo script

Full talk track and troubleshooting: [`DEMO.md`](./DEMO.md).

One command (Windows PowerShell), from the project root:

```powershell
.\scripts\demo.ps1
```

It creates `.env` if needed, ingests only when `chroma_store\` is missing,
starts backend `:8000` + frontend `:3000`, waits for the embedding warm-up, runs
the automated demo pass, and opens http://localhost:3000. Press Enter in that
terminal (or run `.\scripts\stop-demo.ps1`) to stop both servers.

Manual alternative:

1. Start the backend (`uvicorn app.main:app --reload`); wait for the log line
   `warmup complete` so the first answer is fast.
2. Start the frontend (`cd frontend; npm run dev`) and open
   http://localhost:3000.
3. Walk through:
   - **Welcome:** welcome line, 3 example questions, disclaimer.
   - **Factual:** click *“What is the expense ratio of HDFC Large Cap Fund
     Direct Growth?”* → one source link + `Last updated from sources`.
   - **Refusal:** ask *“Should I buy HDFC Flexi Cap?”* → “No advice” + education
     link.
   - **Performance:** ask *“What returns will I get?”* → “No return claims” +
     scheme-information link.
   - **Out-of-scope:** ask *“What is the expense ratio of SBI Bluechip Fund?”* →
     “Not in approved sources”.
   - **PII:** ask *“My PAN is ABCDE1234F”* → “Privacy protected”, nothing stored.
4. Optional: click **Copy** on an answer, then **New chat** to reset.

## Demo pass (Phase 10)

With the backend running, verify the whole walkthrough against the live API:

```powershell
cd backend
python -m scripts.demo_check            # table of PASS/FAIL steps
python -m scripts.demo_check --json     # machine-readable
```

The checker drives health → welcome → 3 examples → advice → performance →
out-of-scope → PII → greeting, and fails on a missing/unapproved citation, >3
sentences, missing freshness date or disclaimer, return figures in refusals, or
PII echoed back. Exit code is non-zero if any step fails.

## Loading the corpus (Phase 1)

```powershell
cd backend
python -m app.pipeline.loader
```

The loader fetches only the five approved URLs (with retry/backoff) and parses
each page into a `Document { url, title, fetched_at, text }`. Groww renders most
scheme facts from the page's embedded `__NEXT_DATA__` JSON, so the loader also
extracts a readable **Key facts** block (expense ratio, exit load, minimum SIP,
minimum investment, lock-in, riskometer, benchmark) from that same public HTML
before appending the visible page text.

### Known content gap

The five approved pages do **not** contain "how to download a capital-gains /
account statement" content. Until a source is added to the approved corpus, the
assistant should answer that question with the out-of-scope/"not in approved
sources" response rather than inventing steps.

## Chunking the corpus (Phase 2)

```powershell
cd backend
python -m app.pipeline.chunker
```

The chunker splits each document into heading-aware chunks (~400–600 tokens,
~50–80 token overlap) and prepends a `"<Scheme> › <Section>"` context header.
Each chunk carries `chunk_id`, `source_url`, `page_title`, `scheme`, `section`,
and `fetched_at` metadata, with deterministic (content-addressed) IDs.

- **Key facts** lines are split into one chunk per fact (`Expense ratio`,
  `Exit load`, `Minimum SIP`, `Lock-in`, `Riskometer`, `Benchmark`), so each
  in-scope topic has its own precisely-labelled chunk.
- **Performance/returns/comparison** sections (e.g. return calculator, returns
  rankings, compare similar funds, the AMC scheme list) are **not indexed**, in
  line with the "no performance claims" rule.
- The AMC page is trimmed to general AMC content plus the approved ELSS scheme;
  out-of-scope scheme blocks are skipped.

Current corpus: **115 chunks** across the 5 pages (at last ingestion).

## Seeding the vector store (Phase 3)

```powershell
cd backend
python -m scripts.ingest
```

This runs the full offline pipeline — **Loading → Chunking → Embedding →
ChromaDB upsert** — and is idempotent (the collection is rebuilt on every run).

- **Embedding model:** `all-MiniLM-L6-v2` (loaded once, normalized vectors).
- **Vector DB:** ChromaDB persistent client at `./chroma_store`, collection
  `hdfc_mf_faq`, cosine distance.
- **Manifest:** `ingest_manifest.json` at the project root records the run time,
  source `fetched_at`, page list, chunk counts, and collection count.
- The first run downloads the model from Hugging Face and may take a minute.

After seeding, `GET /health` reports `"collection_ready": true`.

## Retrieval (Phase 4)

```powershell
cd backend
python -m app.pipeline.retriever "expense ratio of HDFC Large Cap Fund"
```

The retriever embeds the query with the **same** `all-MiniLM-L6-v2` model,
searches ChromaDB for the top `TOP_K` chunks, and returns `RetrievedChunk`
objects with text, metadata, and a similarity score.

- **Scheme filter:** if the query names a scheme (Large Cap, Flexi Cap/equity,
  ELSS/tax saver, Mid Cap), retrieval is restricted to that scheme's chunks. If
  the filter returns nothing, it falls back to an unfiltered search.
- **Confidence gate:** when the best score is below `SIM_THRESHOLD` (0.30) and
  the query is not a known general FAQ, results are flagged `low_confidence=True`
  so the response layer can return a "not in approved sources" answer instead of
  guessing.
- **General FAQs** (e.g. "how to download a capital gains statement") bypass the
  gate; the generation/guardrail layer decides the final response.

Typical warm retrieval latency on CPU is ~45–70 ms per query.

## Generation (Phase 5)

```powershell
cd backend
python -m app.generation.generator "What is the expense ratio of HDFC Large Cap Fund?"
```

This runs **retrieval → generation** end-to-end. The generator calls Groq with
`GROQ_MODEL` at low temperature (0.1) and a fixed prompt that:

- uses only the retrieved context,
- answers in at most three sentences,
- cites exactly one source URL from the context,
- forbids advice and return computation/comparison,
- says the information is not in the approved sources when the context lacks it,
- appends `Last updated from sources: <date>`.

It retries once on timeout/connection/5xx errors, then returns a **grounded
fallback** answer built from the top retrieved chunk (with its source URL and
date) instead of crashing.

> Set `GROQ_API_KEY` in `.env` (copy `.env.example` first) to use the live model.
> Without a key, the CLI still runs and returns the grounded fallback, clearly
> marked `fallback: True`.

## Guardrails & response contract (Phase 6)

`app/guardrails.py` classifies each message **before** retrieval so refusals
never depend on the LLM:

| Intent | Triggers | Response |
|---|---|---|
| `pii_block` | PAN/Aadhaar patterns, 10-digit phone, email, OTP/account/IFSC keywords | Privacy-safe message, nothing stored |
| `refusal` | “should I buy/sell/hold”, “good fund”, “will it go up”, recommendations | Polite refusal + educational link |
| `out_of_scope` | Non-corpus AMCs/schemes (SBI, Axis, Kotak, HDFC Small Cap, …) | “Not in approved sources” + supported list |
| `performance` | returns, CAGR, XIRR, profit, “how much will I earn”, comparisons | No computation; link to scheme information |
| `greeting` | hi/hello, “what can you do”, “help”, empty input | Welcome-style reply |
| `fact` | everything else | Normal retrieval → generation |

`app/response_builder.py` enforces the contract **after** generation:

- trims to **≤3 sentences** (decimal/abbreviation-aware sentence splitting),
- removes inline URLs/source labels/freshness lines and attaches **exactly one**
  citation that belongs to `config.CORPUS`,
- sets `last_updated_from_sources` from chunk metadata,
- appends `Facts-only. No investment advice.`,
- falls back to the top retrieved chunk (or a safe “not in approved sources”
  response) on any violation.

`app/templates.py` holds the refusal/greeting texts and the 3 welcome examples.
The educational link is Groww’s mutual-funds page; performance questions link to
the approved HDFC AMC overview as the stable, in-corpus factsheet destination.

## Approved corpus

Only these five pages may ever be loaded (no internal links, no other pages):

1. AMC overview — https://groww.in/mutual-funds/amc/hdfc-mutual-funds
2. Large Cap — https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth
3. Flexi Cap — https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth
4. ELSS — https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth
5. Mid Cap — https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth

## Safety rules

Facts-only. No investment advice. No performance claims. No PII. Every factual
answer cites exactly one approved source and is at most three sentences.
