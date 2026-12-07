# PRD — Groww Mutual Fund FAQ Assistant (HDFC Mutual Fund)

| Field | Detail |
|---|---|
| **Product** | Facts-only FAQ assistant for HDFC Mutual Fund schemes on Groww |
| **Type** | Working demo prototype (RAG-based) |
| **Platform reference** | Groww — https://groww.in/ |
| **AMC in scope** | HDFC Mutual Fund |
| **Status** | Draft |
| **Owner** | TBD |
| **Last updated** | 2026-12-06 |

---

## 1. Overview

We are building a small, **facts-only FAQ assistant** that answers factual questions about HDFC Mutual Fund schemes — expense ratio, exit load, minimum SIP, lock-in (ELSS), riskometer, benchmark, and how to download statements — using **only official public pages**.

Every answer must include **one clear source link**. The assistant gives **no investment advice**. The product is a demo project intended to show a clean, production-style RAG pipeline and a professional UI that Groww could realistically ship.

---

## 2. Problem Statement

Retail investors comparing mutual fund schemes repeatedly ask the same factual questions (expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark, statement downloads). Today this means manually scanning fund pages, and support/content teams answer the same questions over and over.

There is a need for a lightweight assistant that:

- Returns **accurate, cited facts** from official public pages.
- **Never gives advice** or makes performance claims.
- Refuses opinionated or portfolio questions politely.
- Is fast, transparent, and trustworthy.

---

## 3. Goals & Non-Goals

### 3.1 Goals

1. Answer factual mutual fund queries for a defined set of HDFC schemes using only the approved source pages.
2. Attach exactly **one source citation link** to every answer.
3. Refuse opinionated/portfolio questions with a polite, facts-only message plus a relevant educational link.
4. Keep every answer **≤ 3 sentences**, with a **"Last updated from sources:"** stamp.
5. Demonstrate an explicit, staged RAG pipeline: **Loading → Chunking → Embedding → Retrieval → Generation**.
6. Deliver a polished, Groww-quality chat UI (welcome line, 3 example questions, input box at bottom, answers on top, disclaimer).

### 3.2 Non-Goals

- No investment advice, recommendations, or "should I buy/sell" answers.
- No return computation, comparison, or performance claims.
- No scraping of internal links or pages beyond the approved corpus.
- No handling or storage of PII (PAN, Aadhaar, account numbers, OTPs, emails, phone numbers).
- No authentication, portfolio integration, or transaction flows.
- No coverage of AMCs or schemes outside the defined scope.

---

## 4. Target Users

| Persona | Need |
|---|---|
| **Retail investor comparing schemes** | Quick, cited facts to compare schemes without reading long pages. |
| **Support / content team** | A reliable reference for answering repetitive mutual fund questions. |
| **Demo evaluator / stakeholder** | A clear, end-to-end demonstration of a well-architected RAG prototype. |

---

## 5. Scope

### 5.1 Corpus (Approved Sources)

Scope is limited to **one AMC (HDFC Mutual Fund)** and **5 schemes**. Only the pages below may be loaded. **Do not scrape internal links or any other pages.**

| # | Page | URL |
|---|---|---|
| 1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

### 5.2 In-Scope Question Types

- Expense ratio of a scheme
- Exit load
- Minimum SIP / minimum investment
- Lock-in period (ELSS)
- Riskometer
- Benchmark
- How to download capital-gains / account statements

### 5.3 Out of Scope

- "Should I buy/sell/hold?" and any opinionated or portfolio questions.
- Return calculations, comparisons, or performance claims.
- Questions about schemes or AMCs not in the corpus.
- Any PII submission.

---

## 6. Functional Requirements

| ID | Requirement | Priority |
|---|---|---|
| **FR-1** | Accept a natural-language question via a chat input box. | Must |
| **FR-2** | Answer factual queries **only**, drawn from the approved corpus. | Must |
| **FR-3** | Include **exactly one** clear source citation link in every answer. | Must |
| **FR-4** | Refuse opinionated/portfolio questions with a polite, facts-only message and a relevant educational link. | Must |
| **FR-5** | Keep answers **≤ 3 sentences** and append **"Last updated from sources: <date>"**. | Must |
| **FR-6** | Display a welcome line, **3 example questions**, and the note **"Facts-only. No investment advice."** | Must |
| **FR-7** | Render chat in a Claude/ChatGPT-style layout: answers on top, input box fixed at the bottom. | Must |
| **FR-8** | Show a persistent disclaimer snippet in the UI (facts-only, no advice). | Must |
| **FR-9** | Reject or avoid storing any PII entered by the user. | Must |
| **FR-10** | When a question is outside the corpus, respond honestly that the information isn't available in the approved sources. | Should |
| **FR-11** | Link to the official factsheet when performance/returns are asked (no computed claims). | Should |

---

## 7. RAG Architecture

The demo must make **each RAG stage explicit**. Each stage is its own implementation phase.

```
Approved URLs ──▶ [1] Loading ──▶ [2] Chunking ──▶ [3] Embedding ──▶ ChromaDB
                                                                        │
User question ──▶ [4] Retrieval ──▶ [5] Generation (Groq LLM) ──▶ Cited answer
```

| Stage | Description | Implementation |
|---|---|---|
| **1. Loading** | Fetch and parse only the 5 approved pages. No internal links, no other pages. | HTML/text loader scoped to the corpus list |
| **2. Chunking** | Split loaded content into retrieval-friendly chunks. Strategy is at the coding agent's discretion (e.g., section-aware / heading-based with overlap). | Chosen by implementation agent |
| **3. Embedding** | Embed chunks into vectors. | **all-MiniLM-L6-v2** |
| **4. Retrieval** | Retrieve top-k relevant chunks for the user query. | **ChromaDB** vector store |
| **5. Generation** | Generate a ≤3-sentence, cited, facts-only answer with refusal handling. | **Groq** — model `qwen/qwen3.8-27b` |

### 7.1 Fixed Technology Choices

- **Embedding model:** `all-MiniLM-L6-v2`
- **Vector DB:** ChromaDB
- **LLM provider:** Groq (API key from https://console.groq.com/keys)
- **LLM model:** `qwen/qwen3.8-27b`

---

## 8. UI / UX Requirements

- **Layout:** Chat interface similar to Claude/ChatGPT — conversation/answers area on top, input box anchored at the bottom.
- **Welcome state:** A welcome line, **3 clickable example questions**, and the note: *"Facts-only. No investment advice."*
- **Answers:** Concise (≤3 sentences), with one visible source link and a "Last updated from sources:" line.
- **Refusals:** Polite, facts-only message with a relevant educational link — never a lecture.
- **Disclaimer:** Persistent snippet in the UI: *"Facts-only. No investment advice."*
- **Visual quality:** Professional, clean, Groww-grade polish — usable as-is by a real product team.
- **Accessibility:** Readable contrast, keyboard-friendly input, responsive layout.

### 8.1 Example Questions (Welcome State)

1. "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
2. "What is the lock-in period for HDFC ELSS Tax Saver Fund?"
3. "How do I download my capital-gains statement?"

---

## 9. Content, Safety & Compliance Rules

| Rule | Requirement |
|---|---|
| **Public sources only** | No screenshots of app backend; no third-party blogs as sources. |
| **No PII** | Do not accept or store PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers. |
| **No performance claims** | Do not compute or compare returns; link to the official factsheet if asked. |
| **Clarity & transparency** | Answers ≤3 sentences; append "Last updated from sources:". |
| **No advice** | Refuse opinionated/portfolio questions politely with an educational link. |
| **Citation discipline** | Exactly one source link per answer, from the approved corpus. |

---

## 10. Non-Functional Requirements

- **Accuracy:** Answers must be grounded in retrieved corpus content; no hallucinated facts.
- **Traceability:** Every answer maps to a corpus page.
- **Latency:** Target response time suitable for a demo chat (< ~5s typical).
- **Privacy:** No PII persistence; no logging of sensitive user inputs.
- **Reliability:** Graceful handling of out-of-scope or ambiguous queries.
- **Maintainability:** Stage-separated pipeline so each phase can be demonstrated and replaced independently.

---

## 11. User Stories & Acceptance Criteria

**US-1 — Factual answer with citation**
> As a retail investor, I want to ask a factual question and get a short, cited answer.

- *Given* an in-scope factual question, *when* I submit it, *then* I receive an answer ≤3 sentences with exactly one source link and a "Last updated from sources:" line.

**US-2 — Advice refusal**
> As a user, I want the assistant to decline advice requests politely.

- *Given* "Should I buy HDFC Flexi Cap?", *when* I submit it, *then* I receive a polite facts-only refusal with a relevant educational link — no recommendation.

**US-3 — Out-of-scope honesty**
> As a user, I want to know when information isn't available.

- *Given* a question outside the corpus, *when* I submit it, *then* the assistant states the info isn't in the approved sources rather than guessing.

**US-4 — Welcome experience**
> As a first-time user, I want guidance on what to ask.

- *Given* I open the app, *then* I see a welcome line, 3 example questions, and "Facts-only. No investment advice."

**US-5 — PII safety**
> As a privacy-conscious user, I want my sensitive data not to be stored.

- *Given* I enter PII-like data, *then* the system does not accept or persist it.

---

## 12. Success Metrics

| Metric | Target |
|---|---|
| Citation present in answers | 100% of factual answers |
| Answers within 3-sentence limit | ≥ 95% |
| Advice/portfolio refusals handled correctly | 100% of advice-style prompts |
| Grounded accuracy on sample Q&A set | ≥ 90% |
| PII accepted/stored | 0 instances |
| Out-of-corpus hallucination rate | ~0% |

---

## 13. Implementation Phases

Each RAG stage is a distinct phase.

| Phase | Deliverable |
|---|---|
| **Phase 0 — Setup** | Project scaffold, env/keys (Groq), corpus list finalized. |
| **Phase 1 — Loading** | Loader that fetches/parses only the 5 approved pages. |
| **Phase 2 — Chunking** | Chunking strategy implemented and validated. |
| **Phase 3 — Embedding** | `all-MiniLM-L6-v2` embeddings generated and stored. |
| **Phase 4 — Retrieval** | ChromaDB indexing + top-k retrieval working. |
| **Phase 5 — Generation** | Groq `qwen/qwen3.8-27b` answer generation with citation, refusal, and length rules. |
| **Phase 6 — UI** | Groww-grade chat UI with welcome state, example questions, disclaimer. |
| **Phase 7 — QA & Demo** | Sample Q&A validation, safety checks, demo-ready build. |

---

## 14. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Source pages change or become unavailable | Store load timestamp; show "Last updated from sources:". |
| Hallucinated facts | Strict grounding + "not in approved sources" fallback. |
| Advice leakage | Explicit refusal prompt policy + test suite of advice prompts. |
| PII capture | Input filtering and no persistence of sensitive fields. |
| Performance/returns questions | Always route to official factsheet link, never compute. |
| Scope creep beyond 5 pages | Hard-code approved corpus; block other URLs. |

---

## 15. Open Questions

1. Should the "Last updated from sources:" date reflect page-fetch date or a manual content date?
2. Which educational link should be used for advice refusals (e.g., a Groww learn article)?
3. Is the demo single-session only, or should chat history persist across refreshes?
4. Final model ID confirmation for Groq (`qwen/qwen3.8-27b`).

---

## 16. Appendix — Example Interaction

**User:** "What is the exit load for HDFC ELSS Tax Saver Fund Direct Plan Growth?"

**Assistant:** "HDFC ELSS Tax Saver Fund Direct Plan Growth has a lock-in of 3 years; exit load details are listed on its official Groww page. Source: https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth — Last updated from sources: 2026-12-06."

**User:** "Should I invest in this fund?"

**Assistant:** "I can only share facts, not investment advice. You can explore official scheme details to make your own informed decision. Learn more: https://groww.in/mutual-funds — Facts-only. No investment advice."
