"""
Retrieval + groundedness evaluation on the SEPARATE test project.

  1. Creates a throwaway user in the test project (deleted at the end).
  2. Ingests the 6 fixture documents with the real chunker and real
     embeddings (FastEmbed bge-small, local).
  3. For each of the 24 questions, measures hit@5 = "a chunk containing the
     expected phrase is in the top 5" for:
       - vector only      (hybrid_match_embeddings with full_text_weight 0)
       - hybrid           (0.7 vector + 0.3 full-text, the production setting)
       - hybrid + rerank  (8 hybrid candidates, LLM re-rank, keep 5)
  4. Groundedness: runs the real agent on each question (retrieval as in
     production, tools disabled) and checks the answer contains the exact
     expected value.

Needs backend/.env.test (test project) and backend/.env (GROQ_API_KEY only).
Run from backend/:  python scripts/eval_retrieval.py [--no-llm]
Writes the numbers to stdout and to docs/evidence/eval_<date>.json.
Cost: ~24 re-rank + ~24-48 chat calls, roughly $0.02 in total.
"""
import asyncio
import json
import os
import secrets
import sys
import time
import uuid
from datetime import date

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)
from dotenv import dotenv_values  # noqa: E402

test_env = dotenv_values(os.path.join(BACKEND, ".env.test"))
prod_env = dotenv_values(os.path.join(BACKEND, ".env"))
if not test_env.get("SUPABASE_URL"):
    sys.exit("backend/.env.test is missing: this script only runs against the test project.")
if test_env["SUPABASE_URL"].rstrip("/") == (prod_env.get("SUPABASE_URL") or "").rstrip("/"):
    sys.exit("backend/.env.test points at PRODUCTION. Refusing to run.")
os.environ.update(SUPABASE_URL=test_env["SUPABASE_URL"], SUPABASE_SERVICE_ROLE_KEY=test_env["SUPABASE_SERVICE_ROLE_KEY"],
                  GROQ_API_KEY=prod_env.get("GROQ_API_KEY", ""))

from services import chat_service, document_ingestion, hybrid_search, llm_router  # noqa: E402
from services.embeddings import generate_embedding  # noqa: E402
from services.supabase_client import supabase  # noqa: E402
from tests.eval.fixtures import DOCUMENTS, QUESTIONS  # noqa: E402

USE_LLM = "--no-llm" not in sys.argv


def make_user() -> str:
    email = f"yudo-eval-{uuid.uuid4().hex[:10]}@example.com"
    return supabase.auth.admin.create_user(
        {"email": email, "password": secrets.token_urlsafe(24), "email_confirm": True}).user.id


def ingest(user_id: str) -> int:
    total = 0
    for name, text in DOCUMENTS.items():
        doc_id = document_ingestion.create_pending_document(user_id, name, name, len(text), "text/plain")
        rows = document_ingestion.build_chunk_rows(user_id, doc_id, text, name)
        total += document_ingestion.insert_chunks(rows, doc_id)
    return total


def search(user_id: str, query: str, semantic: float, full_text: float, k: int) -> list[dict]:
    return supabase.rpc("hybrid_match_embeddings", {
        "query_text": query, "query_embedding": generate_embedding(query), "match_count": k,
        "p_user_id": user_id, "p_source_type": None,
        "semantic_weight": semantic, "full_text_weight": full_text}).execute().data or []


def hit(rows: list[dict], phrase: str) -> bool:
    return any(phrase in (r.get("content") or "") for r in rows[:5])


async def no_log(**kwargs):
    return None


def main() -> None:
    llm_router.log_agent_call = no_log  # the throwaway user has no agent_logs to keep
    user_id = make_user()
    results = []
    try:
        chunks = ingest(user_id)
        print(f"ingested {len(DOCUMENTS)} documents -> {chunks} chunks")
        for question, doc, phrase, value in QUESTIONS:
            row = {"question": question, "doc": doc,
                   "vector": hit(search(user_id, question, 1.0, 0.0, 5), phrase),
                   "hybrid": hit(search(user_id, question, 0.7, 0.3, 5), phrase)}
            if USE_LLM:
                candidates = search(user_id, question, 0.7, 0.3, 8)
                reranked = asyncio.run(hybrid_search.rerank_candidates(question, candidates, user_id, top_k=5))
                row["hybrid_rerank"] = hit(reranked, phrase)
                time.sleep(4)
                messages = chat_service.build_messages("Kavya", [], question, reranked)
                answer = asyncio.run(chat_service.run_agent(messages, user_id, question, "lite"))
                row["grounded"] = value.lower() in answer.lower()
                row["answer"] = answer[:200]
                time.sleep(8)  # stay under the 8,000 tokens/minute on-demand limit
            results.append(row)
            print(json.dumps({k: v for k, v in row.items() if k != "answer"}))
    finally:
        supabase.auth.admin.delete_user(user_id)  # cascades to documents and embeddings

    n = len(results)
    summary = {"questions": n, "documents": len(DOCUMENTS), "chunks": chunks,
               "embedding_model": "BAAI/bge-small-en-v1.5"}
    for key in ("vector", "hybrid", "hybrid_rerank", "grounded"):
        if key in results[0]:
            summary[f"{key}_rate"] = round(sum(r[key] for r in results) / n, 3)
            summary[f"{key}_count"] = f"{sum(r[key] for r in results)}/{n}"
    print("\nSUMMARY", json.dumps(summary, indent=2))
    out = os.path.join(BACKEND, "..", "docs", "evidence", f"eval_{date.today().isoformat()}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "results": results}, f, indent=2)
    print("saved", os.path.normpath(out))


if __name__ == "__main__":
    main()
