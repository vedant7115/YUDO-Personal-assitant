import json
import time
import logging
from typing import List, Dict, Any, Optional
from services.supabase_client import supabase
from services.gemini_service import generate_embedding, groq_client, GROQ_MODEL
from services.cost_tracker import log_agent_call
from prompts.rerank import RERANK_SYSTEM_PROMPT, build_rerank_user_prompt

logger = logging.getLogger(__name__)


async def hybrid_search(
    query: str,
    user_id: str,
    source_type: Optional[str] = None,
    match_count: int = 8
) -> List[Dict[str, Any]]:
    """
    Retrieve the user's most relevant chunks via the hybrid_match_embeddings RPC
    (migration 0002). Postgres runs both searches and fuses them in one query:
      - semantic: pgvector cosine similarity on the 768-dim embedding (weight 0.7)
      - keyword:  full-text search on the generated `fts` tsvector column (weight 0.3)

    Inputs:  query text, user_id (every row is filtered by it), optional source_type.
    Outputs: up to match_count rows: id, document_id, content, source_type,
             file_url, context, similarity.
    Model:   FastEmbed bge-base-en-v1.5 for the query vector (local).
    Cost:    $0 (local embedding plus one Postgres RPC; no LLM call).
    """
    query_embedding = generate_embedding(query)
    try:
        res = supabase.rpc("hybrid_match_embeddings", {
            "query_text": query,
            "query_embedding": query_embedding,
            "match_count": match_count,
            "p_user_id": user_id,
            "p_source_type": source_type,
        }).execute()
        rows = res.data or []
    except Exception as e:
        logger.error(f"hybrid_match_embeddings RPC failed | user={user_id} | error={e}")
        return []

    logger.info(
        f"hybrid_match_embeddings called | user={user_id} | source={source_type or 'all'} "
        f"| results={len(rows)} | top_doc_ids={[r.get('document_id') for r in rows[:3]]}"
    )
    return rows


async def rerank_candidates(
    query: str,
    candidates: List[Dict[str, Any]],
    user_id: str,
    top_k: int = 5
) -> List[Dict[str, Any]]:
    """
    Ask the LLM to score each candidate 0-10 for relevance and keep the top_k.

    Inputs:  query, candidates from hybrid_search, user_id (for logging), top_k.
    Outputs: top_k candidates sorted by rerank_score; on any error, falls back
             to the RPC order (candidates[:top_k]).
    Model:   Groq GROQ_MODEL (default openai/gpt-oss-120b).
    Cost:    ~600-900 input + ~30 output tokens, about $0.0001-0.0002 per call;
             logged to agent_logs with tokens, cost and latency.
    """
    if not candidates:
        return []

    # If only 1 candidate, no need for full LLM re-ranking
    if len(candidates) <= 1:
        return candidates

    snippets_prompt = "\n".join(
        f"[{i+1}] {c.get('content', '')[:300]}" for i, c in enumerate(candidates)
    )

    system_prompt = (
        "You are an AI relevance re-ranker. Given a user query and candidate document snippets, "
        "score the relevance of each snippet to answering the query on a scale of 0 to 10 (10 = directly answers, 0 = irrelevant). "
        "Respond ONLY with a JSON object in this format: {\"scores\": [score_1, score_2, ...]}"
    )

    prompt = f"Query: {query}\n\nCandidate Snippets:\n{snippets_prompt}"

    start_time = time.time()
    try:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ],
            temperature=0.0
        )
        latency_ms = int((time.time() - start_time) * 1000)

        usage = getattr(response, "usage", None)
        in_tokens = getattr(usage, "prompt_tokens", 0) if usage else 0
        out_tokens = getattr(usage, "completion_tokens", 0) if usage else 0

        # Parse scores
        raw_content = response.choices[0].message.content or "{}"
        clean_content = raw_content.strip()
        if "```json" in clean_content:
            clean_content = clean_content.split("```json")[1].split("```")[0].strip()
        elif "```" in clean_content:
            clean_content = clean_content.split("```")[1].split("```")[0].strip()

        parsed = json.loads(clean_content)
        scores = parsed.get("scores", [])

        # Log re-rank step to agent_logs
        await log_agent_call(
            user_id=user_id,
            conversation_turn=f"Re-rank for: {query[:60]}",
            iteration=1,
            model=GROQ_MODEL,
            latency_ms=latency_ms,
            status="success",
            tools_called=[{"name": "rerank", "arguments": {"candidates_count": len(candidates), "top_k": top_k}}],
            input_tokens=in_tokens,
            output_tokens=out_tokens
        )

        # Attach scores to candidates and sort
        scored_candidates = []
        for idx, cand in enumerate(candidates):
            score = float(scores[idx]) if idx < len(scores) else 0.0
            cand_copy = dict(cand)
            cand_copy["rerank_score"] = score
            scored_candidates.append(cand_copy)

        scored_candidates.sort(key=lambda x: x.get("rerank_score", 0.0), reverse=True)
        return scored_candidates[:top_k]

    except Exception as e:
        latency_ms = int((time.time() - start_time) * 1000)
        logger.warning(f"Re-ranking failed, falling back to RRF order: {e}")
        # Log failure to agent_logs
        await log_agent_call(
            user_id=user_id,
            conversation_turn=f"Re-rank for: {query[:60]}",
            iteration=1,
            model=GROQ_MODEL,
            latency_ms=latency_ms,
            status="error",
            error_message=str(e)
        )
        return candidates[:top_k]
