from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from middleware.auth import get_current_user
from services import limits, meter_service
from services.meter_service import MeterError

router = APIRouter(prefix="/api/meter", tags=["Daily Meter"])


class TasksRequest(BaseModel):
    tasks: list[str]
    month: str | None = None  # "YYYY-MM"; defaults to the current month


class CheckinRequest(BaseModel):
    task_index: int
    done: bool
    day: str | None = None  # "YYYY-MM-DD"; defaults to today


def _run(action):
    """
    Run a meter_service call and turn its errors into clear HTTP errors:
    400 for a bad request, 503 if the Daily Meter tables haven't been created yet.
    """
    try:
        return action()
    except MeterError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        if "meter_" in str(e) and "schema cache" in str(e):
            raise HTTPException(status_code=503, detail="Daily Meter isn't set up yet: database migration 0005 hasn't been run.")
        raise


@router.get("")
def get_meter(month: str | None = None, user=Depends(get_current_user)):
    """Tasks, ticks and stats for one month."""
    return _run(lambda: meter_service.get_month_view(user.id, month))


@router.put("/tasks")
def put_tasks(request: TasksRequest, user=Depends(get_current_user)):
    """Replace the month's task list (max 10)."""
    def action():
        limits.check_meter_tasks(user.id, len([t for t in request.tasks if t.strip()]))
        meter_service.set_tasks(user.id, request.month, request.tasks)
        return meter_service.get_month_view(user.id, request.month)
    return _run(action)


@router.put("/checkin")
def put_checkin(request: CheckinRequest, user=Depends(get_current_user)):
    """Tick or un-tick one task on one day."""
    def action():
        day = meter_service.parse_day(request.day)
        meter_service.set_checkin(user.id, day, request.task_index, request.done)
        return meter_service.get_month_view(user.id, day.strftime("%Y-%m"))
    return _run(action)
