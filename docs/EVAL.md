# Retrieval evaluation

**Status: harness written, not run yet.** It needs the separate Supabase test
project (`backend/.env.test`). No numbers are claimed until it runs.

## What it measures

- **Data:** 6 synthetic personal documents (rental agreement, health insurance,
  resume, gym plan, trip itinerary, salary slip) in `backend/tests/eval/fixtures.py`.
  Each document is padded with boilerplate, so it splits into 8-10 chunks (52 in
  total). Finding the right *chunk* is the test, not just the right document.
- **Questions:** 24. Each names the phrase that the correct chunk contains and
  the exact value a grounded answer must include.
- **hit@5:** a chunk containing the expected phrase is in the top 5, for:
  1. vector only: `hybrid_match_embeddings` with full-text weight 0
  2. hybrid: 0.7 vector + 0.3 full-text (the production setting)
  3. hybrid + rerank: 8 hybrid candidates, LLM re-rank, keep 5
- **Groundedness:** the real agent answers each question (tools off), and we
  check that the answer contains the expected value word for word.

## How to run

```bash
cd backend
python scripts/eval_retrieval.py          # full run, about 10 minutes, about $0.02 of Groq
python scripts/eval_retrieval.py --no-llm # hit@5 for vector and hybrid only, $0
```

The script creates a throwaway user in the test project and deletes it at the
end. It writes `docs/evidence/eval_<date>.json`.

## Results

_Not run yet._

## Known limits

- The documents are synthetic and few. The numbers show the pipeline works; they
  do not prove quality on real users' files.
- Vector-only mode still returns keyword-only rows with score 0 at the bottom
  of the list, because the SQL function always runs both branches.
