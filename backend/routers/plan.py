from fastapi import APIRouter, Depends

from middleware.auth import get_current_user
from services import limits

router = APIRouter(prefix="/api/plan", tags=["Plan"])


@router.get("")
def get_plan(user=Depends(get_current_user)):
    """The user's plan, its limits, today's usage and the next plan up."""
    return limits.plan_summary(user.id)
