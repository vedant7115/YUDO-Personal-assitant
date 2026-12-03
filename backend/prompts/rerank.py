"""Prompt for the LLM re-ranking step in services/hybrid_search.rerank_candidates."""

RERANK_SYSTEM_PROMPT = (
    "You are an AI relevance re-ranker. Given a user query and candidate document snippets, "
    "score the relevance of each snippet to answering the query on a scale of 0 to 10 "
    "(10 = directly answers, 0 = irrelevant). "
    "Respond ONLY with a JSON object in this format: {\"scores\": [score_1, score_2, ...]}"
)

SNIPPET_PREVIEW_CHARS = 300


def build_rerank_user_prompt(query: str, snippets: list[str]) -> str:
    """Number each snippet (truncated to SNIPPET_PREVIEW_CHARS) under the query."""
    numbered = "\n".join(
        f"[{i+1}] {text[:SNIPPET_PREVIEW_CHARS]}" for i, text in enumerate(snippets)
    )
    return f"Query: {query}\n\nCandidate Snippets:\n{numbered}"
