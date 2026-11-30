"""Every tool call is validated by its Pydantic model before any DB access."""
import pytest

from services import agent_tools


@pytest.fixture(autouse=True)
def no_db(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("database must not be touched for invalid args")
    monkeypatch.setattr(agent_tools, "supabase", type("NoDB", (), {"table": staticmethod(boom)}))


@pytest.mark.parametrize("name,args,fragment", [
    ("add_timeline_event", {"event_title": "Exam", "event_date": "next friday"}, "event_date"),
    ("add_timeline_event", {"event_date": "2026-12-01"}, "event_title"),
    ("add_note", {"content": ""}, "content"),
    ("add_note", {"content": "x" * 2001}, "content"),
    ("add_note", {"content": "ok", "user_id": "someone-else"}, "user_id"),
    ("add_goal", {"goal_title": "Learn Go", "deadline": "soon"}, "deadline"),
    ("add_journal_entry", {"entry_text": "ok", "mood": "furious"}, "mood"),
    ("set_month_tasks", {"tasks": []}, "tasks"),
    ("set_month_tasks", {"tasks": ["t"] * 11}, "tasks"),
    ("set_month_tasks", {"tasks": ["x" * 61]}, "tasks"),
    ("log_day", {"done": ["Gym"], "day": "2026-13-40"}, "day"),
    ("delete_everything", {}, "Unknown tool"),
])
def test_invalid_args_return_error_not_crash(name, args, fragment):
    result = agent_tools.execute_tool(name, args, "user-1")
    assert "error" in result and fragment in result["error"]


def test_valid_args_are_normalised():
    clean, error = agent_tools.validate_args("add_goal", {"goal_title": "  Learn Go  ", "deadline": "2026-12-31"})
    assert error is None
    assert clean == {"goal_title": "Learn Go", "description": "", "deadline": "2026-12-31"}


def test_schema_sent_to_llm_matches_models():
    names = {t["function"]["name"] for t in agent_tools.TOOLS}
    assert len(names) == 11
    event = next(t for t in agent_tools.TOOLS if t["function"]["name"] == "add_timeline_event")
    assert event["function"]["parameters"]["required"] == ["event_title", "event_date"]
