import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

import logging

# Send INFO logs from our own modules (services.*, routers.*) to the console.
# uvicorn only configures its own loggers, so without this they are dropped.
logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s: %(message)s")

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
    version="2.0.0"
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
    request.state.request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    response = await call_next(request)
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
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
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


def get_git_commit_hash() -> str:
    try:
        import subprocess
        res = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True)
        return res.stdout.strip()
    except Exception:
        return "unknown"


@app.on_event("startup")
async def startup_event():
    import logging
    from services.llm_router import CHAT_MODEL, SMALL_MODEL
    commit_hash = get_git_commit_hash()
    logging.getLogger("uvicorn.info").info(
        f"🚀 YUDO Backend booted | Commit: {commit_hash} | chat model: {CHAT_MODEL} | small model: {SMALL_MODEL}"
    )


# ── Health Check ──────────────────────────────────────────────────────────────
@app.get("/")
def root():
    return {"message": "YUDO Backend is running", "version": "2.0.0"}


@app.get("/health")
def health():
    return {"status": "healthy", "service": "YUDO FastAPI"}



# ── Entry Point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
