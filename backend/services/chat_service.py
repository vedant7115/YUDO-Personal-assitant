"""
One chat turn, start to finish:

  1. retrieve   hybrid search over the user's memory (+ LLM re-rank when it helps)
  2. remember   load the last few turns so follow-up questions make sense
  3. answer     run the agent loop: the model may call tools, we run them, repeat
  4. save       store the question and the answer (with its sources)

The router (routers/chat.py) only passes the request in and the result out.
"""
import json
import logging
import time
from datetime import date

from prompts.agent import build_agent_system_prompt
from services.agent_tools import TOOLS, execute_tool
from services.cost_tracker import log_agent_call
from services.gemini_service import GROQ_MODEL, groq_client
from services.hybrid_search import hybrid_search, rerank_candidates
from services.supabase_client import supabase

logger = logging.getLogger(__name__)

HISTORY_MESSAGES = 16        # last 8 question/answer pairs go back to the model
MAX_TOOL_ROUNDS = 5          # safety cap on model -> tool -> model loops
RERANK_MIN_CANDIDATES = 4    # with 3 or fewer snippets, send them all and skip the re-rank call
SOURCE_MIN_RERANK = 5        # re-rank score (0-10) a snippet needs to be shown as a source
SOURCE_MIN_SIMILARITY = 0.5  # used instead when re-ranking was skipped
FALLBACK_ERROR = "I couldn't reach the AI service just now. Please try again."


# ── Chat history (table: chat_messages, migration 0004) ──────────────────────

def load_history(user_id: str, limit: int = HISTORY_MESSAGES) -> list[dict]:
    """Oldest-first list of recent messages. Returns [] if the table isn't there yet."""
    try:
        rows = supabase.table("chat_messages").select("id, role, content, sources, created_at") \
            .eq("user_id", user_id).order("created_at", desc=True).limit(limit).execute().data or []
        return list(reversed(rows))
    except Exception as e:
        logger.warning(f"chat history unavailable (run migration 0004?): {e}")
        return []


def save_message(user_id: str, role: str, content: str, sources: list | None = None) -> None:
    """Store one message. A failure here must never break the chat itself."""
    try:
        supabase.table("chat_messages").insert(
            {"user_id": user_id, "role": role, "content": content, "sources": sources or []}
        ).execute()
    except Exception as e:
        logger.warning(f"chat message not saved (run migration 0004?): {e}")


def clear_history(user_id: str) -> None:
    supabase.table("chat_messages").delete().eq("user_id", user_id).execute()


# ── Retrieval ────────────────────────────────────────────────────────────────

async def retrieve_memory(query: str, user_id: str) -> list[dict]:
    """
    Find the memory snippets most relevant to the question.

    Model: FastEmbed (local) for the search; Groq GROQ_MODEL for re-ranking.
    Cost:  $0 when re-rank is skipped (3 or fewer candidates), else ~$0.0002.
    """
    candidates = await hybrid_search(query=query, user_id=user_id, match_count=8)
    if len(candidates) < RERANK_MIN_CANDIDATES:
        return candidates
    return await rerank_candidates(query=query, candidates=candidates, user_id=user_id, top_k=5)


def _is_strong(snippet: dict) -> bool:
    """Was this snippet relevant enough to show the user as a source?"""
    if "rerank_score" in snippet:
        return snippet["rerank_score"] >= SOURCE_MIN_RERANK
    return (snippet.get("similarity") or 0) >= SOURCE_MIN_SIMILARITY


def to_sources(snippets: list[dict]) -> list[dict]:
    """Slim, display-ready version of the strong snippets (max 3)."""
    sources = []
    for s in [x for x in snippets if _is_strong(x)][:3]:
        label = s.get("context") or (s.get("content") or "").strip().split("\n")[0]
        sources.append({
            "id": s.get("id"),
            "source_type": s.get("source_type"),
            "document_id": s.get("document_id"),
            "label": label[:60],
            "file_url": s.get("file_url"),
        })
    return sources


def _memory_text(snippets: list[dict]) -> str:
    return "\n---\n".join(f"[{s.get('source_type', 'memory')}] {s.get('content', '')}" for s in snippets)


# ── Agent loop ───────────────────────────────────────────────────────────────

def _parse_args(raw: str) -> dict:
    try:
        return json.loads(raw) or {}
    except Exception:
        return {}


async def run_agent(messages: list[dict], user_id: str, query: str) -> str:
    """
    Ask the model; while it asks for tools, run them and ask again.

    Inputs:  messages (system + history + question), user_id, the raw question (for logs).
    Outputs: the final answer text.
    Model:   Groq GROQ_MODEL (default openai/gpt-oss-120b).
    Cost:    ~1,500-2,500 input + ~150 output tokens per round, about $0.0003-0.0005;
             every round is logged to agent_logs.
    """
    for round_no in range(1, MAX_TOOL_ROUNDS + 1):
        started = time.time()
        try:
            response = groq_client.chat.completions.create(
                model=GROQ_MODEL, messages=messages, tools=TOOLS, tool_choice="auto"
            )
        except Exception as err:
            await log_agent_call(user_id=user_id, conversation_turn=query, iteration=round_no, model=GROQ_MODEL,
                                 latency_ms=int((time.time() - started) * 1000), status="error", error_message=str(err))
            logger.warning(f"Groq error on round {round_no}: {err}")
            return FALLBACK_ERROR

        reply = response.choices[0].message
        calls = reply.tool_calls or []
        usage = getattr(response, "usage", None)
        await log_agent_call(
            user_id=user_id, conversation_turn=query, iteration=round_no, model=GROQ_MODEL,
            latency_ms=int((time.time() - started) * 1000), status="success",
            tools_called=[{"name": c.function.name, "arguments": _parse_args(c.function.arguments)} for c in calls],
            input_tokens=getattr(usage, "prompt_tokens", 0), output_tokens=getattr(usage, "completion_tokens", 0),
        )

        if not calls:
            return reply.content or "Done."

        # Record the model's tool request, then each tool's result, and loop.
        messages.append({
            "role": "assistant",
            "content": reply.content or "",
            "tool_calls": [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name, "arguments": c.function.arguments}} for c in calls],
        })
        for c in calls:
            try:
                result = execute_tool(c.function.name, _parse_args(c.function.arguments), user_id)
            except Exception as tool_err:
                logger.warning(f"Tool {c.function.name} failed: {tool_err}")
                result = {"error": str(tool_err)}
            messages.append({"role": "tool", "tool_call_id": c.id, "name": c.function.name,
                             "content": json.dumps(result, default=str)})

    return "I couldn't finish that in a reasonable number of steps. Please try a simpler request."


# ── Entry point ──────────────────────────────────────────────────────────────

def _first_name(user) -> str:
    meta = getattr(user, "user_metadata", None) or {}
    return str(meta.get("full_name") or meta.get("name") or "").split(" ")[0]


async def answer(user, query: str) -> dict:
    """Run one full chat turn for the signed-in user and return {answer, sources}."""
    snippets = await retrieve_memory(query, user.id)
    history = load_history(user.id)

    system = build_agent_system_prompt(_first_name(user), date.today().strftime("%A, %d %B %Y"), _memory_text(snippets))
    messages = [{"role": "system", "content": system}]
    messages += [{"role": m["role"], "content": m["content"]} for m in history]
    messages.append({"role": "user", "content": query})

    reply = await run_agent(messages, user.id, query)
    sources = [] if reply == FALLBACK_ERROR else to_sources(snippets)

    save_message(user.id, "user", query)
    if reply != FALLBACK_ERROR:
        save_message(user.id, "assistant", reply, sources)
    return {"answer": reply, "sources": sources}
