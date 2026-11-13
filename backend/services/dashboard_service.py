"""
Dashboard numbers for one user. The six queries are independent, so they run
in parallel threads: total time is roughly the slowest query, not the sum
(measured: ~3.3 s sequential before this change).
"""
from concurrent.futures import ThreadPoolExecutor

from services.supabase_client import supabase
from services.documents_service import count_documents


def _count_embeddings(user_id: str, source_type: str) -> int:
    res = supabase.table("embeddings").select("id", count="exact") \
        .eq("user_id", user_id).eq("source_type", source_type).execute()
    return res.count or 0


def _goal_statuses(user_id: str) -> list[str]:
    rows = supabase.table("goals").select("status").eq("user_id", user_id).execute().data or []
    return [r["status"] for r in rows]


def _latest_journal(user_id: str):
    rows = supabase.table("journal").select("entry_text, date, mood") \
        .eq("user_id", user_id).order("date", desc=True).limit(1).execute().data
    return rows[0] if rows else None


def _recent_timeline(user_id: str) -> list[dict]:
    return supabase.table("timeline").select("event_title, event_date") \
        .eq("user_id", user_id).order("event_date", desc=True).limit(3).execute().data or []


def get_dashboard_stats(user_id: str) -> dict:
    """Collect every dashboard number for user_id in one parallel round."""
    with ThreadPoolExecutor(max_workers=6) as pool:
        documents = pool.submit(count_documents, user_id)
        notes = pool.submit(_count_embeddings, user_id, "note")
        memories = pool.submit(_count_embeddings, user_id, "memory")
        statuses = pool.submit(_goal_statuses, user_id)
        journal = pool.submit(_latest_journal, user_id)
        timeline = pool.submit(_recent_timeline, user_id)

    goal_statuses = statuses.result()
    return {
        "documents": documents.result(),
        "notes": notes.result(),
        "memories": memories.result(),
        "goals": {
            "total": len(goal_statuses),
            "pending": goal_statuses.count("pending"),
            "in_progress": goal_statuses.count("in-progress"),
            "completed": goal_statuses.count("completed"),
        },
        "latest_journal": journal.result(),
        "recent_timeline": timeline.result(),
    }
