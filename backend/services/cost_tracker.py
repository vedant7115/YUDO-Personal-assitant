"""
Cost and latency log for every LLM call (table: agent_logs).
services/llm_router.py calls log_agent_call after each request.
"""
import asyncio
import logging
from typing import Any, Dict, List, Optional

from services.supabase_client import supabase

logger = logging.getLogger(__name__)

# ==============================================================================
# Model pricing ($ per 1 million tokens).
# IMPORTANT: update this table whenever a model in llm_router.py or the
# provider's prices change. These are estimates; check Groq's pricing page.
# ==============================================================================
MODEL_PRICING_PER_1M = {
    "openai/gpt-oss-120b": {"input": 0.15, "output": 0.60},
    "openai/gpt-oss-20b": {"input": 0.075, "output": 0.30},
    # Last-resort fallback; not on our price sheet yet, so it is costed at the
    # 120b rate (an over-estimate rather than an under-estimate).
    "qwen/qwen3.8-27b": {"input": 0.15, "output": 0.60},
}

DEFAULT_PRICING = {"input": 0.15, "output": 0.60}


def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimated cost in USD for one call, from the pricing table above."""
    pricing = MODEL_PRICING_PER_1M.get(model, DEFAULT_PRICING)
    cost = (input_tokens / 1_000_000.0) * pricing["input"] + (output_tokens / 1_000_000.0) * pricing["output"]
    return round(cost, 6)


async def log_agent_call(
    user_id: str,
    conversation_turn: str,
    iteration: int,
    model: str,
    latency_ms: int,
    status: str,
    purpose: str = "chat",
    tools_called: Optional[List[Dict[str, Any]]] = None,
    input_tokens: Optional[int] = 0,
    output_tokens: Optional[int] = 0,
    error_message: Optional[str] = None,
) -> None:
    """
    Record one LLM call in agent_logs. `purpose` is what the call was for
    ('chat' or 'rerank'); today's chat count is built from it (services/limits.py).
    Never raises: a logging failure must not interrupt the user's conversation.
    """
    in_tok = int(input_tokens or 0)
    out_tok = int(output_tokens or 0)
    row = {
        "user_id": user_id,
        "conversation_turn": conversation_turn,
        "iteration": iteration,
        "tools_called": tools_called or [],
        "model": model,
        "purpose": purpose,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "estimated_cost_usd": calculate_cost(model, in_tok, out_tok) if status == "success" else 0.0,
        "latency_ms": latency_ms,
        "status": status,
        "error_message": error_message,
    }
    try:
        await asyncio.to_thread(lambda: supabase.table("agent_logs").insert(row).execute())
    except Exception as e:
        logger.error(f"agent_logs insert failed (run migration 0006?): {e}")
