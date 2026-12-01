# YUDO: personal memory assistant

[![CI](https://github.com/vedant7115/YUDO-Personal-assitant/actions/workflows/ci.yml/badge.svg?branch=launch-v1)](https://github.com/vedant7115/YUDO-Personal-assitant/actions/workflows/ci.yml)

YUDO stores a person's documents, notes, timeline events, goals, journal and
daily habits, and answers questions about them through a chat agent that
searches that data and can save new entries on request.

**Live:** https://yudo-azure.vercel.app (frontend, Vercel) ·
https://yudo-api.onrender.com/health (backend, Render free plan: the first
request after 15 idle minutes takes 30-60 s while it wakes up).

> What is verified and what is not is listed in
> [YUDO_FINAL_REPORT.md](YUDO_FINAL_REPORT.md) and
> [YUDO_RENOVATION_REPORT.md](YUDO_RENOVATION_REPORT.md). Deployment steps:
> [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Architecture

```mermaid
flowchart LR
  U[Browser: React + Vite] -->|Supabase Auth JWT| API[FastAPI backend]
  U -->|sign-in| AUTH[Supabase Auth]
  API -->|service role, every query filtered by user_id| DB[(Supabase Postgres + pgvector, RLS on every table)]
  API -->|private bucket, 5-min signed URLs| ST[(Supabase Storage)]
  API -->|fallback chain + retry + deadline| LLM[Groq: gpt-oss-120b, gpt-oss-20b, qwen3.8-27b]
  API --> EMB[FastEmbed bge-small-en-v1.5, local, 384-dim]
```

One chat turn: check the daily plan cap, then hybrid search (pgvector cosine 0.7
plus Postgres full-text 0.3, in one SQL function), then optional LLM re-rank,
then the agent loop with 11 validated tools, then the answer is saved with its
sources. Retrieved text is sent as a marked data block, and write tools are only
offered when the user's own message asks for a change.

## Run locally

```bash
# backend
cd backend
pip install -r requirements-dev.txt
cp .env.example .env        # SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, GROQ_API_KEY
uvicorn main:app --reload --port 8000

# frontend
cd frontend-new
npm ci
npm run dev                 # copy .env.example to .env.local first
```

Database: run `backend/schema.sql`, then `backend/migrations/0001...` in order,
in the Supabase SQL Editor.

## Tests

```bash
cd backend && python -m pytest -q        # offline unit tests (Groq and Supabase mocked)
YUDO_INTEGRATION=1 python -m pytest tests/integration -v   # needs a separate test project in backend/.env.test
```

CI (GitHub Actions) runs the backend tests and the frontend lint, build and
`npm audit` on every push and pull request.

## Roadmap (not built)

- "Second brain" features: automatic reminders, weekly summaries, links between memories.
- Payments for the Plus and Pro plans (the limits exist; checkout does not).
- Streaming answers.
