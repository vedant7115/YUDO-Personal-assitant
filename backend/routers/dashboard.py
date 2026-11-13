from fastapi import APIRouter, Depends
from services.dashboard_service import get_dashboard_stats
from middleware.auth import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats")
def dashboard_stats(user=Depends(get_current_user)):
    """
    Dashboard numbers: documents, notes, memories, goal counts, latest journal
    entry and the 3 most recent timeline events.
    A plain `def` route: FastAPI runs it in a worker thread, so its blocking
    Supabase calls don't stall other requests.
    """
    return get_dashboard_stats(user.id)
