"""
The three YUDO plans and what each one allows. This dict is the single source
of truth: the limit checks (services/limits.py), the model router
(services/llm_router.py) and the Settings page all read from here.

To change a price or a limit, change it here and nowhere else.
"""

MB = 1024 * 1024

PLANS = {
    "free": {
        "name": "Free",
        "price_inr": 0,
        "chats_per_day": 15,
        "max_documents": 25,
        "max_storage_bytes": 100 * MB,
        "meter_tasks": 5,
        "model": "lite",
    },
    "plus": {
        "name": "Plus",
        "price_inr": 149,
        "chats_per_day": 50,
        "max_documents": 500,
        "max_storage_bytes": 2048 * MB,
        "meter_tasks": 10,
        "model": "core",
    },
    "pro": {
        "name": "Pro",
        "price_inr": 399,
        "chats_per_day": 150,
        "max_documents": 5000,
        "max_storage_bytes": 10240 * MB,
        "meter_tasks": 10,
        "model": "core",
    },
}

DEFAULT_PLAN = "free"

# Order used when suggesting an upgrade: free -> plus -> pro.
PLAN_ORDER = ["free", "plus", "pro"]


def get_plan(plan_id: str | None) -> dict:
    """The limits for a plan id; unknown or missing ids fall back to Free."""
    return PLANS.get(plan_id or DEFAULT_PLAN, PLANS[DEFAULT_PLAN])


def next_plan(plan_id: str) -> str | None:
    """The plan one step up, or None if the user is already on the top plan."""
    position = PLAN_ORDER.index(plan_id) if plan_id in PLAN_ORDER else 0
    return PLAN_ORDER[position + 1] if position + 1 < len(PLAN_ORDER) else None
