"""
Tools the chat agent can call, and the code that runs them.

TOOLS is the list sent to the LLM (name, description, JSON-schema parameters).
execute_tool() runs one call for one user. Every tool is scoped to user_id,
so the model can only ever read or write the signed-in user's rows.
"""
from datetime import date

from pydantic import ValidationError

from services import meter_service
from services import limits
from services.embeddings import generate_embedding
from services.supabase_client import supabase
from services.tool_schemas import TOOL_SPECS, tool_definitions


# Everything the LLM may call, built from the Pydantic models so the schema
# the model sees and the check the server runs are the same thing.
TOOLS = tool_definitions(set(TOOL_SPECS))


def validate_args(name: str, raw_args: dict) -> tuple[dict | None, str | None]:
    """
    Check one tool call's arguments against its Pydantic model.
    Returns (clean_args, None) or (None, error_message_for_the_model).
    """
    if name not in TOOL_SPECS:
        return None, f"Unknown tool: {name}"
    try:
        model = TOOL_SPECS[name][1].model_validate(raw_args or {})
    except ValidationError as err:
        problems = "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'arguments'}: {e['msg']}" for e in err.errors())
        return None, f"Invalid arguments for {name}: {problems}"
    return model.model_dump(mode="json"), None


def _rows(table: str, user_id: str, order: str, columns: str = "*") -> list[dict]:
    return supabase.table(table).select(columns).eq("user_id", user_id).order(order, desc=True).execute().data or []


def execute_tool(name: str, raw_args: dict, user_id: str) -> dict:
    """
    Validate, then run one tool call for one user. Returns a small JSON-able
    result for the model. Invalid arguments come back as {"error": ...} so the
    model can correct itself; they never reach the database.
    """
    args, error = validate_args(name, raw_args)
    if error:
        return {"error": error}
    if name == "add_timeline_event":
        supabase.table("timeline").insert({
            "user_id": user_id,
            "event_title": args.get("event_title"),
            "event_date": args.get("event_date"),
            "description": args["description"],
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
            "description": args["description"],
            "status": "pending",
            "deadline": args["deadline"],
        }).execute()
        return {"status": "saved", "goal": args.get("goal_title")}

    if name == "list_goals":
        return {"goals": _rows("goals", user_id, "created_at", "goal_title, description, status, deadline")}

    if name == "add_journal_entry":
        supabase.table("journal").insert({
            "user_id": user_id,
            "entry_text": args.get("entry_text"),
            "mood": args["mood"],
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
