"""
Plan limits: who is on which plan, how much they have used, and the checks
that stop a request when a limit is reached.

A check either returns quietly or raises LimitReached. main.py turns that
exception into HTTP 402 with a message the UI shows in an upgrade card.

No LLM is involved here: every check is one or two small database queries.
"""
import logging
from datetime import datetime, timedelta, timezone

from services.llm_router import DISPLAY_NAMES
from services.plans import DEFAULT_PLAN, PLANS, get_plan, next_plan
from services.supabase_client import supabase

logger = logging.getLogger(__name__)

# "Today" means the Indian calendar day: limits reset at midnight IST.
IST = timezone(timedelta(hours=5, minutes=30))


class LimitReached(Exception):
    """A plan limit was hit. `code` says which one; `message` is shown to the user."""

    def __init__(self, code: str, message: str, plan: str, limit: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.plan = plan
        self.limit = limit


# ── Who is on which plan ─────────────────────────────────────────────────────

def get_profile(user_id: str) -> dict:
    """
    The user's plan row: {plan, plan_until, daily_chat_override}.
    No row, an expired paid plan, or a missing table all mean the Free plan.
    """
    free = {"plan": DEFAULT_PLAN, "plan_until": None, "daily_chat_override": None}
    try:
        rows = supabase.table("profiles").select("plan, plan_until, daily_chat_override") \
            .eq("user_id", user_id).limit(1).execute().data or []
    except Exception as e:
        logger.warning(f"profiles unavailable (run migration 0006?): {e}")
        return free
    if not rows:
        return free

    profile = rows[0]
    until = profile.get("plan_until")
    if until and datetime.fromisoformat(until.replace("Z", "+00:00")) < datetime.now(timezone.utc):
        profile["plan"] = DEFAULT_PLAN  # the paid period is over
    if profile.get("plan") not in PLANS:
        profile["plan"] = DEFAULT_PLAN
    return profile


def chat_limit(profile: dict) -> int:
    """Chats allowed per day: the hand-set override if there is one, else the plan's."""
    override = profile.get("daily_chat_override")
    return override if override is not None else get_plan(profile["plan"])["chats_per_day"]


# ── How much has been used ───────────────────────────────────────────────────

def start_of_today_utc() -> str:
    """Midnight IST today, as a UTC timestamp the database can compare against."""
    midnight = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(timezone.utc).isoformat()


def chats_today(user_id: str) -> int:
    """
    Chats the user has had today. One chat = one agent_logs row with
    purpose 'chat', iteration 1 and status 'success' (later tool rounds of the
    same chat have iteration 2+, failed calls are not counted).
    """
    try:
        res = supabase.table("agent_logs").select("id", count="exact") \
            .eq("user_id", user_id).eq("purpose", "chat").eq("iteration", 1).eq("status", "success") \
            .gte("created_at", start_of_today_utc()).execute()
        return res.count or 0
    except Exception as e:
        logger.warning(f"could not count today's chats (run migration 0006?): {e}")
        return 0


def document_usage(user_id: str) -> tuple[int, int]:
    """(number of documents, total bytes) the user has stored."""
    rows = supabase.table("documents").select("size_bytes") \
        .eq("user_id", user_id).neq("status", "failed").execute().data or []
    return len(rows), sum(int(r.get("size_bytes") or 0) for r in rows)


# ── The checks ───────────────────────────────────────────────────────────────

def check_chat(user_id: str) -> dict:
    """Raise LimitReached if today's chats are used up. Returns the profile."""
    profile = get_profile(user_id)
    limit = chat_limit(profile)
    if chats_today(user_id) >= limit:
        raise LimitReached(
            "chat_limit",
            f"You've used all {limit} chats for today. They reset at midnight.",
            profile["plan"], limit,
        )
    return profile


def check_upload(user_id: str, new_file_bytes: int) -> None:
    """Raise LimitReached if one more file would pass the plan's file or storage limit."""
    profile = get_profile(user_id)
    plan = get_plan(profile["plan"])
    count, used_bytes = document_usage(user_id)

    if count >= plan["max_documents"]:
        raise LimitReached(
            "document_limit",
            f"Your plan stores up to {plan['max_documents']} documents. Delete one or upgrade to add more.",
            profile["plan"], plan["max_documents"],
        )
    if used_bytes + new_file_bytes > plan["max_storage_bytes"]:
        limit_mb = plan["max_storage_bytes"] // (1024 * 1024)
        raise LimitReached(
            "storage_limit",
            f"This file would pass your plan's {limit_mb} MB of storage. Delete a document or upgrade.",
            profile["plan"], limit_mb,
        )


def check_meter_tasks(user_id: str, task_count: int) -> None:
    """Raise LimitReached if the plan allows fewer Daily Meter tasks than asked for."""
    profile = get_profile(user_id)
    allowed = get_plan(profile["plan"])["meter_tasks"]
    if task_count > allowed:
        raise LimitReached(
            "meter_task_limit",
            f"Your plan tracks up to {allowed} daily tasks.",
            profile["plan"], allowed,
        )


# ── For the Settings page and the upgrade card ───────────────────────────────

def _public_plan(plan_id: str) -> dict:
    """One plan in the shape the UI shows."""
    plan = get_plan(plan_id)
    return {
        "id": plan_id,
        "name": plan["name"],
        "price_inr": plan["price_inr"],
        "chats_per_day": plan["chats_per_day"],
        "max_documents": plan["max_documents"],
        "max_storage_mb": plan["max_storage_bytes"] // (1024 * 1024),
        "meter_tasks": plan["meter_tasks"],
        "model_name": DISPLAY_NAMES[plan["model"]],
    }


def plan_summary(user_id: str) -> dict:
    """The user's plan, its limits, today's usage, and the next plan up (if any)."""
    profile = get_profile(user_id)
    current = _public_plan(profile["plan"])
    current["chats_per_day"] = chat_limit(profile)
    documents, storage_bytes = document_usage(user_id)
    upgrade = next_plan(profile["plan"])
    return {
        "plan": current,
        "plan_until": profile.get("plan_until"),
        "usage": {
            "chats_today": chats_today(user_id),
            "documents": documents,
            "storage_bytes": storage_bytes,
        },
        "next_plan": _public_plan(upgrade) if upgrade else None,
    }
