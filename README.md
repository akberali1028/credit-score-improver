# Credit Score Improver

Upload your credit report PDF and see **where you lost points, month by month, and what to do about it**.
Then ask "what if…" questions in a chat.

> The sample report in `samples/` is **fictional**. The person and accounts do not exist.

## The problem

A credit report is a wall of codes (`000`, `030`, `SMA`…) and numbers. Most people can't tell which
line is hurting their score or which fix matters most. Lenders price home loans by score band, so
that confusion has a real cost: a lower band can mean lakhs more in interest over the loan.

## What it does

1. **Where you lost points:** a month-by-month payment grid per account, ranked issues (late
   payments, high card utilisation, too many enquiries, overdue amounts) with a concrete fix for each,
   and your strengths.
2. **What-if chat:** "What if I pay ₹59k on my HDFC card?" The analysis reruns and shows what
   changes. What-ifs stack, and Reset clears them.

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
```

### AI reads, code calculates

The LLM does only three things: it reads the report into a fixed JSON shape, explains each issue
in plain language, and understands chat messages. **Every number** (utilisation, counts, dates,
amounts to pay) comes from deterministic, unit-tested Python. The app never predicts a score or
claims exact points.

The AI's work is checked:
- its extraction must pass validation (payment codes, balances add up to the report's summary
  total), or it is retried with a larger model;
- if any check still fails, the user fixes the flagged fields before analysis, and every field
  stays editable from the dashboard;
- an explanation that mentions a number that isn't in the data is dropped.

## Privacy

- Name, PAN and date of birth are masked **before** any text leaves the server.
- The data model has no fields for personal details, so they can never be saved.
- The PDF and its raw text are never stored. Only the structured result is stored, and only when you click Save.

## Run it locally

Needs Python 3.12, Node 22, and Docker.

```bash
# 1. secrets: create .env in the repo root
echo GROQ_API_KEY=your_key_here > .env

# 2. database
docker compose up -d postgres

# 3. backend (http://localhost:8000/docs)
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt    # macOS/Linux: .venv/bin/pip
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --reload

# 4. frontend (http://localhost:5173)
cd frontend && npm install && npm run dev
```

## Tests

```bash
cd backend && ../.venv/Scripts/python -m pytest
```

They run offline: the LLM is mocked.

## Stack

React + TypeScript + Vite + Redux Toolkit · FastAPI · LangGraph · Pydantic v2 · pdfplumber ·
Groq (`gpt-oss-20b`, `gpt-oss-120b` fallback) · Postgres 16.

## Roadmap (not built)

- What a better score is worth on your home loan: your EMI and total interest next to the rates
  lenders give higher score bands, using the loan details a lending app already holds
- WhatsApp reminders before each card's statement date
- Error finder and dispute letter (RBI's 30-day resolution rule)
- "Don't close your oldest card" warning
- Auto-suggest a refinance when your score crosses a band
- Live bureau pull instead of PDF upload
