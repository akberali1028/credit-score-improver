# Credit Score Improver

Upload your credit report PDF and see **where you lost points, month by month, and what to do about it**.
Then ask "what if…" questions in a chat.

> The sample report in `samples/` is **fictional**. The person and accounts do not exist.

![Dashboard on desktop: score, payment history, ranked issues and the what-if panel](screenshots/dashboard-desktop.png)

<p>
  <img src="screenshots/dashboard-mobile.png" alt="Dashboard on a phone" width="260">
  <img src="screenshots/chat-mobile.png" alt="What-if chat on a phone" width="260">
</p>

## The problem

A credit report is a wall of codes (`000`, `030`, `SMA`…) and numbers. Most people can't tell which
line is hurting their score or which fix matters most. Lenders price home loans by score band, so
that confusion has a real cost: a lower band can mean lakhs more in interest over the loan.

## What it does

1. **Where you lost points:** a month-by-month payment grid per account (select a late month to jump
   to its fix), ranked issues (late payments, high card utilisation, too many applications, overdue
   amounts) with a concrete fix for each, card utilisation, recent applications, and your strengths.
2. **What-if chat:** "What if I pay ₹59k on my HDFC card?" The app applies the change to a copy of
   your report, reruns the analysis and shows the before and after. What-ifs stack ("and if I also
   stop applying for 6 months?"), and Reset clears them. On a wide screen the chat is a panel beside
   the dashboard; on a phone it opens from a button.
3. **Save:** stores the structured result in Postgres. There are no accounts yet, so nothing reads it
   back; it is the first step towards each user's history (see the roadmap).

## How it works

```mermaid
flowchart LR
  PDF -->|pdfplumber + watermark filter| T[Text]
  T -->|mask name / PAN / DOB| R[Redacted text]
  R -->|LLM 20B, strict JSON| E[CreditReport]
  E -->|checks fail?| F[Retry with 120B]
  E & F -->|checks pass| A[Analysis: pure Python rules]
  E & F -->|problems left| V[User fixes the flagged fields]
  V --> A
  A -->|LLM explains, no new numbers| D[Dashboard]
  D --> C[What-if chat: LLM picks the change, Python recalculates]
  D -->|Save| P[(Postgres)]
```

Three LangGraph graphs in `backend/app`: intake (`graph.py`), analysis (`graph.py`) and what-if
(`chat_graph.py`).

### AI reads, code calculates

The LLM does only three things: it reads the report into a fixed JSON shape, explains each issue
in plain language, and turns chat messages into changes. **Every number** (utilisation, counts,
dates, amounts to pay, every before/after in the chat) comes from deterministic, unit-tested
Python. The app never predicts a score or claims exact points.

The AI's work is checked:
- its extraction must pass validation (payment codes, dates, and totals that match the report's own
  summary box), or it is retried with a larger model;
- if any check still fails, the user fixes the flagged fields before analysis, and every field
  stays editable from the dashboard;
- an explanation that mentions a number that isn't in the data is dropped;
- in the chat, code rejects any change it can't back up: an account that isn't on the report, or an
  amount you never wrote. The reply lists exactly which changes were applied and which were skipped.

Model choice is measured, not assumed: on 9 test chat prompts, `gpt-oss-20b` got 9/9 and
`qwen3.8-27b` 7/9, so the chat uses 20B, with 120B as the backup when 20B is rate-limited.

## Privacy

- Name, PAN and date of birth are masked **before** any text leaves the server.
- The data model has no fields for personal details, so they can never be saved.
- The PDF and its raw text are never stored. Only the structured result is stored, and only when you
  click Save.

## Demo safety

If the AI can't be reached (no internet, rate limit, missing key) and the upload is the sample
report (matched by SHA-256), the app loads `samples/sample_extraction.json` and
`samples/sample_explanations.json` (made from one real run) and shows an "Offline demo data" badge.
Any other PDF gets a clear error. The chat needs the AI, so it says so when offline.

## Run it locally

Needs Python 3.12, Node 22, and Docker.

```bash
# 1. secrets: create .env in the repo root
echo GROQ_API_KEY=your_key_here > .env

# 2. database (the backend connects to it on the first Save; override with DATABASE_URL)
docker compose up -d postgres

# 3. backend (http://localhost:8000/docs)
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt    # macOS/Linux: .venv/bin/pip
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --reload

# 4. frontend, in a second terminal from the repo root (http://localhost:5173)
cd frontend && npm install && npm run dev
```

## Tests

```bash
cd backend && ../.venv/Scripts/python -m pytest
```

62 tests covering the parser, redaction, validation, analyzer, what-if maths, the chat checks, the
offline fallback and Save. They run offline: the LLM is mocked, and Save uses a temporary SQLite file.

## Stack

React, TypeScript, Vite and Redux Toolkit; FastAPI, LangGraph, Pydantic v2 and pdfplumber;
Groq (`gpt-oss-20b`, with `gpt-oss-120b` as backup); Postgres 16 with SQLAlchemy.

## Roadmap (not built)

- Accounts and history: log in, see every saved report, and track progress month to month
  ("HDFC utilisation: 84% in December, 25% now")
- Per-user chat limits enforced on the server (today the limit of 10 questions lives in the browser),
  and cached answers for common questions to save AI requests
- What a better score is worth on your home loan: your EMI and total interest next to the rates
  lenders give higher score bands, using the loan details a lending app already holds
- WhatsApp reminders before each card's statement date
- Error finder and dispute letter (RBI's 30-day resolution rule)
- "Don't close your oldest card" warning
- Auto-suggest a refinance when your score crosses a band
- Live bureau pull instead of PDF upload
