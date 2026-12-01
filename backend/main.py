import os
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

import logging

from services.logging_setup import request_id_var, setup_logging

# JSON log lines on stdout, each tagged with the request id (services/logging_setup.py).
setup_logging()

# ── Routers ──────────────────────────────────────────────────────────────────
from routers.chat import router as chat_router
from routers.documents import router as documents_router
from routers.memory import router as memory_router
from routers.notes import router as notes_router
from routers.timeline import router as timeline_router
from routers.goals import router as goals_router
from routers.journal import router as journal_router
from routers.dashboard import router as dashboard_router
from routers.usage import router as usage_router
from routers.meter import router as meter_router
from routers.plan import router as plan_router
from services.limits import LimitReached
from services.rate_limit import limiter

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="YUDO Backend API",
    description="Personal AI Memory & Life Assistant – Python/FastAPI Backend",
    version="2.1.0"
)

# ── Rate limits (services/rate_limit.py) ──────────────────────────────────────
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)


@app.exception_handler(RateLimitExceeded)
async def rate_limited_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={
        "detail": "Too many requests. Please wait a minute and try again.",
        "request_id": getattr(request.state, "request_id", None),
    })


# ── Request id + no raw errors to clients ─────────────────────────────────────
@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """Give every request an id, return it in X-Request-ID, and use it in error replies."""
    request.state.request_id = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:12]
    token = request_id_var.set(request.state.request_id)
    try:
        response = await call_next(request)
    finally:
        request_id_var.reset(token)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    """Log the real error with the request id; the client only gets a generic message."""
    request_id = getattr(request.state, "request_id", None)
    logging.getLogger("yudo.errors").error(f"unhandled error | request_id={request_id} | {request.url.path}",
                                           exc_info=exc)
    # This reply is built outside the request-id middleware, so set the header here too.
    return JSONResponse(status_code=500, headers={"X-Request-ID": request_id or ""}, content={
        "detail": "Something went wrong. Please try again.", "request_id": request_id,
    })


# ── CORS ──────────────────────────────────────────────────────────────────────
# Only the listed frontends may call the API from a browser. In production set
# ALLOWED_ORIGINS to the Vercel URL, e.g. "https://yudo.vercel.app" (comma-separated
# for more than one). Without it, only the local Vite dev server is allowed.
DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"


def allowed_origins() -> list[str]:
    """Read ALLOWED_ORIGINS, drop blanks and trailing slashes (a browser never sends one)."""
    raw = os.getenv("ALLOWED_ORIGINS") or DEFAULT_ORIGINS
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_credentials=False,  # auth is a bearer token header, not cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)

# ── Route Registration ────────────────────────────────────────────────────────
app.include_router(chat_router)
app.include_router(documents_router)
app.include_router(memory_router)
app.include_router(notes_router)
app.include_router(timeline_router)
app.include_router(goals_router)
app.include_router(journal_router)
app.include_router(dashboard_router)
app.include_router(usage_router)
app.include_router(meter_router)
app.include_router(plan_router)


# ── Plan limits ───────────────────────────────────────────────────────────────
@app.exception_handler(LimitReached)
async def limit_reached_handler(request, exc: LimitReached):
    """A plan limit was hit: answer 402 so the UI can show its upgrade card."""
    return JSONResponse(status_code=402, content={
        "detail": {"code": exc.code, "message": exc.message, "plan": exc.plan, "limit": exc.limit}
    })


APP_VERSION = "2.1.0"


def get_git_commit_hash() -> str:
    """Render sets RENDER_GIT_COMMIT; locally we ask git."""
    if os.getenv("RENDER_GIT_COMMIT"):
        return os.environ["RENDER_GIT_COMMIT"][:7]
    try:
        import subprocess
        res = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True)
        return res.stdout.strip()
    except Exception:
        return "unknown"


COMMIT = get_git_commit_hash()


@app.on_event("startup")
async def startup_event():
    from services.llm_router import CHAT_MODEL, SMALL_MODEL
    logging.getLogger("yudo").info("backend started", extra={"fields": {
        "version": APP_VERSION, "commit": COMMIT, "chat_model": CHAT_MODEL, "small_model": SMALL_MODEL}})


# ── Health Check ──────────────────────────────────────────────────────────────
@app.get("/")
def root():
    return {"message": "YUDO Backend is running", "version": APP_VERSION}


@app.get("/version")
def version():
    return {"version": APP_VERSION, "commit": COMMIT}


@app.get("/health")
@limiter.exempt
def health():
    """
    Liveness + readiness: runs one tiny query against Supabase. Answers 503 if
    the database cannot be reached, so Render (and uptime checks) see it.
    """
    from services.supabase_client import supabase
    started = time.monotonic()
    try:
        supabase.table("profiles").select("user_id").limit(1).execute()
        db, status_code = "ok", 200
    except Exception:
        logging.getLogger("yudo").error("health check: database unreachable", exc_info=True)
        db, status_code = "unreachable", 503
    body = {"status": "healthy" if status_code == 200 else "degraded", "database": db,
            "db_latency_ms": int((time.monotonic() - started) * 1000), "version": APP_VERSION, "commit": COMMIT}
    return JSONResponse(status_code=status_code, content=body)


# ── Entry Point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
