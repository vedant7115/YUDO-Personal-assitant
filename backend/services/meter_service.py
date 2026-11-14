"""
Daily Meter: the user picks up to 10 daily tasks for a month and ticks what
they did each day. This file holds all of its logic; there is no LLM here,
so ticking a task costs nothing.

Data model (migration 0005):
  meter_plans     one row per user per month: tasks = ["Gym", "Read", ...]
  meter_checkins  one row per ticked task per day; no row = not done
"""
import calendar
from collections import Counter
from datetime import date, timedelta

from services.supabase_client import supabase

MAX_TASKS = 10
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class MeterError(ValueError):
    """A request the Daily Meter cannot carry out (bad month, too many tasks, ...)."""


# ── Dates ────────────────────────────────────────────────────────────────────

def month_bounds(month: str | None) -> tuple[date, date]:
    """'2026-11' -> (2026-11-01, 2026-11-30). None means the current month."""
    try:
        first = date.fromisoformat(f"{month}-01") if month else date.today().replace(day=1)
    except ValueError:
        raise MeterError("Month must look like 2026-11")
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
    return first, last


def parse_day(day: str | None) -> date:
    """'2026-11-14' -> date. None means today."""
    try:
        return date.fromisoformat(day) if day else date.today()
    except ValueError:
        raise MeterError("Day must look like 2026-11-14")


# ── Reading and writing rows ─────────────────────────────────────────────────

def get_tasks(user_id: str, first: date) -> list[str]:
    rows = supabase.table("meter_plans").select("tasks") \
        .eq("user_id", user_id).eq("month", first.isoformat()).execute().data
    return rows[0]["tasks"] if rows else []


def set_tasks(user_id: str, month: str | None, tasks: list[str]) -> list[str]:
    """
    Save the month's task list. Names are trimmed, blanks dropped.
    If the list got shorter, ticks for the removed (trailing) tasks are deleted
    so no tick points at a task that no longer exists.
    """
    clean = [t.strip() for t in tasks if t and t.strip()]
    if len(clean) > MAX_TASKS:
        raise MeterError(f"You can track at most {MAX_TASKS} tasks")
    first, last = month_bounds(month)

    supabase.table("meter_plans").upsert(
        {"user_id": user_id, "month": first.isoformat(), "tasks": clean},
        on_conflict="user_id,month",
    ).execute()
    supabase.table("meter_checkins").delete().eq("user_id", user_id) \
        .gte("day", first.isoformat()).lte("day", last.isoformat()) \
        .gte("task_index", len(clean)).execute()
    return clean


def get_checkins(user_id: str, first: date, last: date) -> dict[str, list[int]]:
    """{'2026-11-03': [0, 2], ...}: which task indexes were ticked on each day."""
    rows = supabase.table("meter_checkins").select("day, task_index") \
        .eq("user_id", user_id).gte("day", first.isoformat()).lte("day", last.isoformat()) \
        .execute().data or []
    days: dict[str, list[int]] = {}
    for r in rows:
        days.setdefault(r["day"], []).append(r["task_index"])
    return {d: sorted(ix) for d, ix in days.items()}


def set_checkin(user_id: str, day: date, task_index: int, done: bool) -> None:
    """Tick (insert a row) or un-tick (delete the row) one task on one day."""
    if day > date.today():
        raise MeterError("You can't tick a future day")
    tasks = get_tasks(user_id, day.replace(day=1))
    if not 0 <= task_index < len(tasks):
        raise MeterError("That task doesn't exist this month")

    key = {"user_id": user_id, "day": day.isoformat(), "task_index": task_index}
    if done:
        supabase.table("meter_checkins").upsert(key, on_conflict="user_id,day,task_index").execute()
    else:
        supabase.table("meter_checkins").delete().match(key).execute()


# ── Stats (pure functions: easy to test and explain) ─────────────────────────

def current_streak(days: dict[str, list[int]], today: date) -> int:
    """
    Consecutive days, ending today or yesterday, with at least one task done.
    Today not being ticked yet does not break the streak.
    """
    cursor = today if days.get(today.isoformat()) else today - timedelta(days=1)
    streak = 0
    while days.get(cursor.isoformat()):
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def compute_stats(tasks: list[str], days: dict[str, list[int]], first: date, last: date) -> dict:
    """Summary numbers for one month, counted over the days that have happened so far."""
    today = date.today()
    end = min(last, today)
    elapsed = max((end - first).days + 1, 0)
    total_done = sum(len(ix) for ix in days.values())

    # Average tasks done per weekday, to find the user's strongest day.
    per_weekday: dict[int, list[int]] = {}
    for offset in range(elapsed):
        d = first + timedelta(days=offset)
        per_weekday.setdefault(d.weekday(), []).append(len(days.get(d.isoformat(), [])))
    best = max(per_weekday.items(), key=lambda kv: sum(kv[1]) / len(kv[1]), default=None)

    ticks_per_task = Counter(i for ix in days.values() for i in ix)
    most_skipped = min(range(len(tasks)), key=lambda i: ticks_per_task[i]) if tasks and elapsed else None

    return {
        "streak": current_streak(days, today),
        "total_done": total_done,
        "average_per_day": round(total_done / elapsed, 1) if elapsed else 0,
        "best_weekday": WEEKDAYS[best[0]] if best and sum(best[1]) else None,
        "most_skipped_task": tasks[most_skipped] if most_skipped is not None else None,
        "days_elapsed": elapsed,
    }


# ── What the API and the chat agent call ─────────────────────────────────────

def get_month_view(user_id: str, month: str | None = None) -> dict:
    """Everything the Daily Meter page needs for one month."""
    first, last = month_bounds(month)
    tasks = get_tasks(user_id, first)
    days = get_checkins(user_id, first, last)
    return {
        "month": first.strftime("%Y-%m"),
        "days_in_month": last.day,
        "today": date.today().isoformat(),
        "tasks": tasks,
        "days": days,
        "stats": compute_stats(tasks, days, first, last),
    }


def log_day_by_names(user_id: str, done_names: list[str], day: str | None = None) -> dict:
    """
    Used by the chat agent: "did gym and DSA today". Each name is matched to a
    task by case-insensitive "contains"; names that match nothing are reported back.
    """
    target = parse_day(day)
    tasks = get_tasks(user_id, target.replace(day=1))
    ticked, unknown = [], []
    for name in done_names:
        needle = name.strip().lower()
        match = next((i for i, t in enumerate(tasks) if needle and (needle in t.lower() or t.lower() in needle)), None)
        if match is None:
            unknown.append(name)
        else:
            set_checkin(user_id, target, match, True)
            ticked.append(tasks[match])
    return {"day": target.isoformat(), "ticked": ticked, "not_found": unknown, "tasks_this_month": tasks}
