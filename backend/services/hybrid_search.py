import asyncio
import json
import time
import logging
from typing import List, Dict, Any, Optional
from services.supabase_client import supabase
from services.embeddings import generate_embedding
from services import llm_router
from prompts.rerank import RERANK_SYSTEM_PROMPT, build_rerank_user_prompt

logger = logging.getLogger(__name__)

RERANK_DEADLINE_S = 8.0  # re-ranking is optional: give up quickly and keep the search order


def _search_rows(query: str, user_id: str, source_type: Optional[str], match_count: int) -> list:
    res = supabase.rpc("hybrid_match_embeddings", {
        "query_text": query,
        "query_embedding": generate_embedding(query),
        "match_count": match_count,
        "p_user_id": user_id,
        "p_source_type": source_type,
    }).execute()
    return res.data or []


async def hybrid_search(
    query: str,
    user_id: str,
    source_type: Optional[str] = None,
    match_count: int = 8
) -> List[Dict[str, Any]]:
    """
    Retrieve the user's most relevant chunks via the hybrid_match_embeddings RPC
    (migration 0002). Postgres runs both searches and fuses them in one query:
      - semantic: pgvector cosine similarity on the 384-dim embedding (weight 0.7)
      - keyword:  full-text search on the generated `fts` tsvector column (weight 0.3)

    Inputs:  query text, user_id (every row is filtered by it), optional source_type.
    Outputs: up to match_count rows: id, document_id, content, source_type,
             file_url, context, similarity.
    Model:   FastEmbed bge-small-en-v1.5 for the query vector (local).
    Cost:    $0 (local embedding plus one Postgres RPC; no LLM call).
    """
    try:
        # Embedding (CPU) and the RPC (network) both block, so run them in a thread.
        rows = await asyncio.to_thread(_search_rows, query, user_id, source_type, match_count)
    except Exception as e:
        logger.error(f"hybrid_match_embeddings RPC failed | user={user_id} | error={e}")
        return []

    logger.info(
        f"hybrid_match_embeddings called | user={user_id} | source={source_type or 'all'} "
        f"| results={len(rows)} | top_doc_ids={[r.get('document_id') for r in rows[:3]]}"
    )
    return rows


def _parse_scores(raw: str) -> list:
    """Pull the scores list out of the model's JSON reply (it may be wrapped in ``` fences)."""
    text = (raw or "{}").strip()
    if "```" in text:
        text = text.split("```")[1].removeprefix("json").strip()
    return json.loads(text).get("scores", [])


async def rerank_candidates(
    query: str,
    candidates: List[Dict[str, Any]],
    user_id: str,
    top_k: int = 5,
    yudo_model: str = "lite",
) -> List[Dict[str, Any]]:
    """
    Ask the LLM to score each candidate 0-10 for relevance and keep the top_k.

    Inputs:  query, candidates from hybrid_search, user_id (for logging), top_k,
             yudo_model ("lite" | "core": decides which real model scores).
    Outputs: top_k candidates sorted by rerank_score; on any error, falls back
             to the search order (candidates[:top_k]).
    Model:   via llm_router, purpose "rerank": openai/gpt-oss-20b on Lite,
             openai/gpt-oss-120b on Core.
    Cost:    ~600-900 input + ~150 output tokens, about $0.0001 per call;
             logged to agent_logs with tokens, cost and latency.
    """
    if len(candidates) <= 1:
        return candidates

    messages = [
        {"role": "system", "content": RERANK_SYSTEM_PROMPT},
        {"role": "user", "content": build_rerank_user_prompt(query, [c.get("content", "") for c in candidates])},
    ]
    try:
        reply = await llm_router.complete(
            user_id=user_id, yudo_model=yudo_model, purpose="rerank", messages=messages,
            turn=f"Re-rank for: {query[:60]}", temperature=0.0,
            deadline_at=time.monotonic() + RERANK_DEADLINE_S,
        )
        scores = _parse_scores(reply.content)
    except Exception as e:
        logger.warning(f"Re-ranking failed, keeping the search order: {e}")
        return candidates[:top_k]

    scored = []
    for index, candidate in enumerate(candidates):
        score = float(scores[index]) if index < len(scores) else 0.0
        scored.append({**candidate, "rerank_score": score})
    scored.sort(key=lambda c: c["rerank_score"], reverse=True)
    return scored[:top_k]


