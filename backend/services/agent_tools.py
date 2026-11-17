"""
Tools the chat agent can call, and the code that runs them.

TOOLS is the list sent to the LLM (name, description, JSON-schema parameters).
execute_tool() runs one call for one user. Every tool is scoped to user_id,
so the model can only ever read or write the signed-in user's rows.
"""
from datetime import date

from services import meter_service
from services import limits
from services.embeddings import generate_embedding
from services.supabase_client import supabase


def _tool(name: str, description: str, properties: dict | None = None, required: list[str] | None = None) -> dict:
    """Build one tool definition in the format Groq/OpenAI tool-calling expects."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or []},
        },
    }


_text = lambda desc: {"type": "string", "description": desc}  # noqa: E731 (tiny schema helper)

TOOLS = [
    _tool("add_timeline_event", "Add a dated event, deadline or milestone to the user's timeline.",
          {"event_title": _text("Short title, e.g. 'TCS NQT exam'"),
           "event_date": _text("Date as YYYY-MM-DD"),
           "description": _text("Optional details")},
          ["event_title", "event_date"]),
    _tool("list_timeline_events", "List every event on the user's timeline, newest first."),
    _tool("add_note", "Save a note, fact, expense or reminder to the user's memory.",
          {"content": _text("The note text, written so it makes sense on its own later")}, ["content"]),
    _tool("list_notes", "List all of the user's saved notes."),
    _tool("add_goal", "Create a goal for the user.",
          {"goal_title": _text("Goal title"),
           "description": _text("Optional details"),
           "deadline": _text("Optional deadline as YYYY-MM-DD")},
          ["goal_title"]),
    _tool("list_goals", "List the user's goals with their status and deadlines."),
    _tool("add_journal_entry", "Save a journal entry about the user's day.",
          {"entry_text": _text("The journal text"),
           "mood": _text("One of: happy, motivated, neutral, tired, stressed, sad"),
           "entry_date": _text("Optional date as YYYY-MM-DD (defaults to today)")},
          ["entry_text"]),
    _tool("list_journal_entries", "List the user's journal entries, newest first."),
    _tool("set_month_tasks", "Set the user's Daily Meter task list for the current month (max 10 short task names). Replaces the existing list.",
          {"tasks": {"type": "array", "items": {"type": "string"}, "description": "Task names, e.g. ['Gym', '3 DSA problems']"}},
          ["tasks"]),
    _tool("log_day", "Tick Daily Meter tasks the user says they did on a day.",
          {"done": {"type": "array", "items": {"type": "string"}, "description": "Names of the tasks that were done"},
           "day": _text("Optional date as YYYY-MM-DD (defaults to today)")},
          ["done"]),
    _tool("get_meter_summary", "Get this month's Daily Meter: tasks, which were done each day, streak and averages."),
]


def _rows(table: str, user_id: str, order: str, columns: str = "*") -> list[dict]:
    return supabase.table(table).select(columns).eq("user_id", user_id).order(order, desc=True).execute().data or []


def execute_tool(name: str, args: dict, user_id: str) -> dict:
    """Run one tool call and return a small JSON-able result for the model to read."""
    if name == "add_timeline_event":
        supabase.table("timeline").insert({
            "user_id": user_id,
            "event_title": args.get("event_title"),
            "event_date": args.get("event_date"),
            "description": args.get("description", ""),
        }).execute()
        return {"status": "saved", "event": args.get("event_title"), "date": args.get("event_date")}

    if name == "list_timeline_events":
        return {"events": _rows("timeline", user_id, "event_date", "event_title, event_date, description")}

    if name == "add_note":
        content = args.get("content", "")
        supabase.table("embeddings").insert({
            "user_id": user_id,
            "content": content,
            "embedding": generate_embedding(content),  # local FastEmbed, $0
            "source_type": "note",
        }).execute()
        return {"status": "saved", "note": content}

    if name == "list_notes":
        notes = supabase.table("embeddings").select("content, created_at").eq("user_id", user_id) \
            .eq("source_type", "note").order("created_at", desc=True).execute().data or []
        return {"notes": notes}

    if name == "add_goal":
        supabase.table("goals").insert({
            "user_id": user_id,
            "goal_title": args.get("goal_title"),
            "description": args.get("description", ""),
            "status": "pending",
            "deadline": args.get("deadline") or None,
        }).execute()
        return {"status": "saved", "goal": args.get("goal_title")}

    if name == "list_goals":
        return {"goals": _rows("goals", user_id, "created_at", "goal_title, description, status, deadline")}

    if name == "add_journal_entry":
        supabase.table("journal").insert({
            "user_id": user_id,
            "entry_text": args.get("entry_text"),
            "mood": args.get("mood", "neutral"),
            "date": args.get("entry_date") or date.today().isoformat(),
        }).execute()
        return {"status": "saved"}

    if name == "list_journal_entries":
        return {"entries": _rows("journal", user_id, "date", "entry_text, mood, date")}

    if name == "set_month_tasks":
        limits.check_meter_tasks(user_id, len(args.get("tasks", [])))  # plan limit on task count
        return {"status": "saved", "tasks": meter_service.set_tasks(user_id, None, args.get("tasks", []))}

    if name == "log_day":
        return meter_service.log_day_by_names(user_id, args.get("done", []), args.get("day"))

    if name == "get_meter_summary":
        return meter_service.get_month_view(user_id)

    return {"error": f"Unknown tool: {name}"}
