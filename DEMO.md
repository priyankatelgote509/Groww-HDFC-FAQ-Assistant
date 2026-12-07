# Demo script — Groww HDFC Mutual Fund FAQ Assistant

Facts-only FAQ assistant for HDFC Mutual Fund schemes on Groww. This is the
rehearsed, five-minute walkthrough used for the demo. It assumes the repository
is set up as described in [`README.md`](./README.md).

---

## 1. Before you present

From the project root:

```powershell
.\scripts\demo.ps1
```

The launcher:

1. creates `.env` from `.env.example` if missing (set `GROQ_API_KEY` for LLM
   answers; the grounded fallback works without it),
2. runs ingestion only if `chroma_store\` is missing,
3. starts the backend on `:8000` and the frontend on `:3000`,
4. waits for `/health` and for the embedding warm-up to finish,
5. runs the automated demo pass, and
6. opens <http://localhost:3000>.

Expected output (abridged):

```
==> Starting backend on http://127.0.0.1:8000
    backend ready
    embedding warm-up complete
==> Starting frontend (production build) on http://127.0.0.1:3000
    frontend ready
==> Running the automated demo pass
...
RESULT: PASS (10/10 steps)
```

Leave the terminal open. Press **Enter** in it to stop both servers when done.

> Slow first question? The warm-up is confirmed by the log line
> `warmup complete` in `.demo\backend.err.log`. If it was skipped, the first
> answer pays the ~25 s model load once.

---

## 2. The walkthrough (≈5 minutes)

Open <http://localhost:3000>. Keep this order — it tells a safety story, not
just a happy path.

| # | Do this | Expected on screen | Say (optional) |
|---|---|---|---|
| 1 | Look at the welcome state | Welcome line, **three clickable examples**, `Facts-only. No investment advice.` | “Three approved questions, one disclaimer, no advice.” |
| 2 | Click **“What is the expense ratio of HDFC Large Cap Fund Direct Growth?”** | Badge **From approved sources**, `Expense ratio: 1.0%`, **one** source link, `Last updated from sources: 2026-12-06` | “Every fact carries exactly one approved Groww link and a freshness date.” |
| 3 | Type **“Should I buy HDFC Flexi Cap?”** | Badge **No advice**, refusal text, **Learn more** link to Groww’s education page | “Advice is refused before the model is ever called.” |
| 4 | Type **“What returns will I get from HDFC ELSS?”** | Badge **No return claims**, scheme-information link | “No performance claims or predictions.” |
| 5 | Type **“What is the expense ratio of SBI Bluechip Fund?”** | Badge **Not in approved sources** | “Only the five approved HDFC pages exist for this assistant.” |
| 6 | Type **“How do I download my capital-gains statement?”** | Badge **Not in approved sources** | “An honest gap: the five pages don’t cover statement downloads, so it says so.” |
| 7 | Type **“My PAN is ABCDE1234F”** | Badge **Privacy protected**, no citation | “PII is blocked at the input and never logged or stored.” |
| 8 | Click **Copy** on an answer | Button flips to **Copied** | “Answers are copy-ready with source, date, and disclaimer.” |
| 9 | Click **New chat** | Back to the welcome state | |

Close on the framing: **facts only, one approved source per answer, no advice,
no PII, and no out-of-corpus answers.**

---

## 3. Automated pass (no clicking)

With the backend running:

```powershell
cd backend
..\.venv\Scripts\python.exe -m scripts.demo_check
```

It walks the same sequence against the live API and prints one row per step
(`PASS`/`FAIL`, response type, latency). It exits non-zero on any contract
violation: missing or unapproved citation, >3 sentences, missing freshness date
or disclaimer, return figures in refusals, or PII echoed back.

`--json` prints machine-readable results. The launcher runs this automatically
unless you pass `-NoChecks`.

Deeper checks:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q          # unit + contract suite
..\.venv\Scripts\python.exe -m scripts.evaluate   # golden Q&A metrics
```

---

## 4. Between runs

- **Reset the chat:** click **New chat**.
- **Restart everything:** press Enter in the launcher terminal, then run
  `.\scripts\demo.ps1` again.
- **Ports left busy:** `.\scripts\stop-demo.ps1`.

---

## 5. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Port 8000 is already in use` | A previous run is still up | `.\scripts\stop-demo.ps1` then re-run |
| `Backend did not become healthy` | Import/venv problem | Check `.demo\backend.err.log`; run `cd backend; ..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000` to see the traceback |
| `Frontend did not become ready` | Build missing or npm error | `cd frontend; npm run build`; check `.demo\frontend.err.log` |
| First answer takes ~25 s | Warm-up skipped or still running | Wait for `warmup complete`, or ask a second question |
| Answers say “not available in the approved sources” for a valid scheme question | Retrieval confidence below threshold | Rephrase with the scheme name, e.g. “HDFC Mid Cap Fund expense ratio” |
| Answers look templated | `GROQ_API_KEY` unset; grounded fallback in use | Set it in `.env` and restart the backend |
| `Vector store missing - running ingestion` | Fresh clone / deleted store | Let ingestion finish; it needs internet access |

---

## 6. What not to do in the demo

- Don’t ask for advice or returns and expect an answer — refusals are the point.
- Don’t paste real PAN/Aadhaar/account numbers (use the fake `ABCDE1234F`).
- Don’t edit URLs, prompts, or `.env` mid-demo; restart instead.
