"""
One Pydantic model per agent tool.

These models do two jobs:
  1. They generate the JSON schema sent to the LLM (so the schema and the
     server-side check can never drift apart).
  2. execute_tool() validates every tool call against them before touching
     the database. The model's arguments are untrusted input, exactly like a
     form a stranger filled in.

READ_TOOLS only read the user's data. WRITE_TOOLS change it, so the agent is
offered them only when the user's own message asks for a change
(see services/agent_guard.py).
"""
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TaskName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class _Args(BaseModel):
    # Unknown fields are rejected: a model inventing arguments is a red flag.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoArgs(_Args):
    pass


class AddTimelineEvent(_Args):
    event_title: str = Field(min_length=1, max_length=200, description="Short title, e.g. 'TCS NQT exam'")
    event_date: date = Field(description="Date as YYYY-MM-DD")
    description: str = Field(default="", max_length=1000, description="Optional details")


class AddNote(_Args):
    content: str = Field(min_length=1, max_length=2000,
                         description="The note text, written so it makes sense on its own later")


class AddGoal(_Args):
    goal_title: str = Field(min_length=1, max_length=200, description="Goal title")
    description: str = Field(default="", max_length=1000, description="Optional details")
    deadline: date | None = Field(default=None, description="Optional deadline as YYYY-MM-DD")


class AddJournalEntry(_Args):
    entry_text: str = Field(min_length=1, max_length=5000, description="The journal text")
    mood: Literal["happy", "motivated", "neutral", "tired", "stressed", "sad"] = "neutral"
    entry_date: date | None = Field(default=None, description="Optional date as YYYY-MM-DD (defaults to today)")


class SetMonthTasks(_Args):
    tasks: list[TaskName] = Field(min_length=1, max_length=10,
                             description="Task names, e.g. ['Gym', '3 DSA problems'] (max 10)")


class LogDay(_Args):
    done: list[TaskName] = Field(min_length=1, max_length=10, description="Names of the tasks that were done")
    day: date | None = Field(default=None, description="Optional date as YYYY-MM-DD (defaults to today)")


# name -> (description for the LLM, argument model)
TOOL_SPECS: dict[str, tuple[str, type[_Args]]] = {
    "add_timeline_event": ("Add a dated event, deadline or milestone to the user's timeline.", AddTimelineEvent),
    "list_timeline_events": ("List every event on the user's timeline, newest first.", NoArgs),
    "add_note": ("Save a note, fact, expense or reminder to the user's memory.", AddNote),
    "list_notes": ("List all of the user's saved notes.", NoArgs),
    "add_goal": ("Create a goal for the user.", AddGoal),
    "list_goals": ("List the user's goals with their status and deadlines.", NoArgs),
    "add_journal_entry": ("Save a journal entry about the user's day.", AddJournalEntry),
    "list_journal_entries": ("List the user's journal entries, newest first.", NoArgs),
    "set_month_tasks": ("Set the user's Daily Meter task list for the current month (max 10 short task names). "
                        "Replaces the existing list, so the server asks the user to confirm first.", SetMonthTasks),
    "log_day": ("Tick Daily Meter tasks the user says they did on a day.", LogDay),
    "get_meter_summary": ("Get this month's Daily Meter: tasks, which were done each day, streak and averages.", NoArgs),
}

WRITE_TOOLS = {"add_timeline_event", "add_note", "add_goal", "add_journal_entry", "set_month_tasks", "log_day"}
READ_TOOLS = set(TOOL_SPECS) - WRITE_TOOLS


def _schema(model: type[_Args]) -> dict:
    """JSON schema for the LLM, without the pydantic titles it does not need."""
    schema = model.model_json_schema()
    for prop in schema.get("properties", {}).values():
        prop.pop("title", None)
    return {"type": "object", "properties": schema.get("properties", {}), "required": schema.get("required", [])}


def tool_definitions(names: set[str]) -> list[dict]:
    """Tool list in the Groq/OpenAI format, only for the given tool names."""
    return [
        {"type": "function", "function": {"name": n, "description": desc, "parameters": _schema(model)}}
        for n, (desc, model) in TOOL_SPECS.items() if n in names
    ]
