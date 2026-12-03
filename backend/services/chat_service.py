"""
One chat turn, start to finish:

  0. check      stop here (HTTP 402) if today's chats are used up
  1. retrieve   hybrid search over the user's memory (+ LLM re-rank when it helps)
  2. remember   load the last few turns so follow-up questions make sense
  3. answer     run the agent loop: the model may call tools, we run them, repeat
  4. save       store the question and the answer (with its sources)

Prompt-injection defences (services/agent_guard.py) are applied in step 3:
retrieved text is sent as a delimited, low-trust data block; write tools are
offered only when the user's own message asks for a change; tool calls that
were not offered are refused; replacing the Daily Meter list needs a "yes";
replies that recite the system prompt are replaced.

The router (routers/chat.py) only passes the request in and the result out.
"""
import asyncio
import json
import logging
import time
from datetime import date

from prompts.agent import build_agent_system_prompt, build_data_message
from services.agent_tools import execute_tool, validate_args
from services import agent_guard, limits, llm_router, meter_service
from services.hybrid_search import hybrid_search, rerank_candidates
from services.plans import get_plan
from services.tool_schemas import tool_definitions
from services.supabase_client import supabase

logger = logging.getLogger(__name__)

HISTORY_MESSAGES = 16        # last 8 question/answer pairs go back to the model
MAX_TOOL_ROUNDS = 5          # safety cap on model -> tool -> model loops
RERANK_MIN_CANDIDATES = 4    # with 3 or fewer snippets, send them all and skip the re-rank call
SOURCE_MIN_RERANK = 5        # re-rank score (0-10) a snippet needs to be shown as a source
SOURCE_MIN_SIMILARITY = 0.5  # used instead when re-ranking was skipped
TURN_DEADLINE_S = 30.0       # the whole agent loop (all rounds) must finish within this
FALLBACK_ERROR = ("I couldn't reach the AI service just now, so I haven't answered or changed anything. "
                  "Please try again in a minute.")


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

async def retrieve_memory(query: str, user_id: str, yudo_model: str) -> list[dict]:
    """
    Find the memory snippets most relevant to the question.

    Model: FastEmbed (local) for the search; re-ranking goes through llm_router
           (openai/gpt-oss-20b on Lite, openai/gpt-oss-120b on Core).
    Cost:  $0 when re-rank is skipped (3 or fewer candidates), else ~$0.0001.
    """
    candidates = await hybrid_search(query=query, user_id=user_id, match_count=8)
    if len(candidates) < RERANK_MIN_CANDIDATES:
        return candidates
    return await rerank_candidates(query=query, candidates=candidates, user_id=user_id, top_k=5, yudo_model=yudo_model)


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
        })
    return sources


# ── Agent loop ───────────────────────────────────────────────────────────────

def _parse_args(raw: str) -> dict:
    try:
        return json.loads(raw) or {}
    except Exception:
        return {}


def run_tool_call(name: str, raw_args: dict, user_id: str, allowed: set[str], user_message: str) -> dict:
    """
    Server-side gate in front of execute_tool. The model's request is refused when:
      - the tool was not offered this turn (e.g. a write tool on a read-only question);
      - it would replace a non-empty Daily Meter list without the user's "yes".
    """
    if name not in allowed:
        logger.warning(f"refused tool call not offered this turn: {name}")
        return {"error": f"{name} is not available for this request. Only the user can ask to change their data."}
    if name == "set_month_tasks":
        args, error = validate_args(name, raw_args)
        if error:
            return {"error": error}
        current = meter_service.get_tasks(user_id, meter_service.month_bounds(None)[0])
        if agent_guard.needs_confirmation(current, user_message):
            return {"needs_confirmation": True, "current_tasks": current, "proposed_tasks": args["tasks"],
                    "instruction": "Nothing was changed. Show both lists and ask the user to reply 'yes, replace' to confirm."}
    return execute_tool(name, raw_args, user_id)


async def run_agent(messages: list[dict], user_id: str, query: str, yudo_model: str) -> str:
    """
    Ask the model; while it asks for tools, run them (through run_tool_call) and ask again.

    Inputs:  messages (system + history + question + retrieved data), user_id,
             the user's own latest message (decides which tools are allowed),
             yudo_model ("lite" | "core").
    Outputs: the final answer text.
    Model:   via llm_router, purpose "chat" (Groq GROQ_MODEL, default openai/gpt-oss-120b).
    Cost:    ~1,500-2,500 input + ~150 output tokens per round, about $0.0003-0.0005;
             every round is logged to agent_logs by the router.
    """
    allowed = agent_guard.allowed_tools(query)
    tools = tool_definitions(allowed)
    deadline_at = time.monotonic() + TURN_DEADLINE_S
    for round_no in range(1, MAX_TOOL_ROUNDS + 1):
        try:
            reply = await llm_router.complete(
                user_id=user_id, yudo_model=yudo_model, purpose="chat", messages=messages,
                turn=query, iteration=round_no, tools=tools, deadline_at=deadline_at,
            )
        except Exception as err:  # AllModelsFailed, or anything unexpected
            logger.warning(f"LLM error on round {round_no}: {err}")
            return FALLBACK_ERROR

        calls = reply.tool_calls or []
        if not calls:
            text = reply.content or "Done."
            return agent_guard.PROMPT_LEAK_REPLY if agent_guard.leaks_system_prompt(text) else text

        # Record the model's tool request, then each tool's result, and loop.
        messages.append({
            "role": "assistant",
            "content": reply.content or "",
            "tool_calls": [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name, "arguments": c.function.arguments}} for c in calls],
        })
        for c in calls:
            try:
                result = await asyncio.to_thread(
                    run_tool_call, c.function.name, _parse_args(c.function.arguments), user_id, allowed, query)
            except limits.LimitReached as limit_err:
                result = {"error": limit_err.message}
            except Exception as tool_err:
                logger.warning(f"Tool {c.function.name} failed: {tool_err}")
                result = {"error": "The tool failed. Tell the user it did not work."}
            messages.append({"role": "tool", "tool_call_id": c.id, "name": c.function.name,
                             "content": json.dumps(result, default=str)})

    return "I couldn't finish that in a reasonable number of steps. Please try a simpler request."


# ── Entry point ──────────────────────────────────────────────────────────────

def _first_name(user) -> str:
    meta = getattr(user, "user_metadata", None) or {}
    return str(meta.get("full_name") or meta.get("name") or "").split(" ")[0]


def build_messages(first_name: str, history: list[dict], query: str, snippets: list[dict]) -> list[dict]:
    """
    Order: our rules (system) -> past turns -> the retrieved data block -> the question.
    The data block is its own message, wrapped in <retrieved_data>, so stored
    text is never mixed into the system prompt.
    """
    system = build_agent_system_prompt(first_name, date.today().strftime("%A, %d %B %Y"))
    messages = [{"role": "system", "content": system}]
    messages += [{"role": m["role"], "content": m["content"]} for m in history]
    messages.append({"role": "user", "content": build_data_message(agent_guard.wrap_retrieved(snippets))})
    messages.append({"role": "user", "content": query})
    return messages


async def answer(user, query: str) -> dict:
    """
    Run one full chat turn for the signed-in user and return {answer, sources}.
    Raises limits.LimitReached (shown as HTTP 402) when today's chats are used up.
    """
    # Database calls block, so they run in a thread; the event loop stays free.
    profile = await asyncio.to_thread(limits.check_chat, user.id)
    yudo_model = get_plan(profile["plan"])["model"]

    snippets = await retrieve_memory(query, user.id, yudo_model)
    history = await asyncio.to_thread(load_history, user.id)

    messages = build_messages(_first_name(user), history, query, snippets)

    reply = await run_agent(messages, user.id, query, yudo_model)
    sources = [] if reply == FALLBACK_ERROR else to_sources(snippets)

    await asyncio.to_thread(save_message, user.id, "user", query)
    if reply != FALLBACK_ERROR:
        await asyncio.to_thread(save_message, user.id, "assistant", reply, sources)
    return {"answer": reply, "sources": sources}
