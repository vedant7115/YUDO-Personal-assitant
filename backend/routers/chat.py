from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from middleware.auth import get_current_user
from services import chat_service
from services.rate_limit import CHAT_PER_USER, limiter, user_or_ip

MAX_QUESTION_CHARS = 2000

router = APIRouter(prefix="/api/agent", tags=["Chat"])


class ChatRequest(BaseModel):
    query: str = Field(max_length=MAX_QUESTION_CHARS)


@router.post("/chat")
@limiter.limit(CHAT_PER_USER, key_func=user_or_ip)
async def chat(request: Request, body: ChatRequest, user=Depends(get_current_user)):
    """One chat turn: search the user's memory, let the agent answer or use tools."""
    query = body.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")
    return await chat_service.answer(user, query)


@router.get("/history")
def history(user=Depends(get_current_user)):
    """The user's recent chat messages, oldest first."""
    return {"messages": chat_service.load_history(user.id, limit=60)}


@router.delete("/history")
def delete_history(user=Depends(get_current_user)):
    """Clear the user's chat history."""
    chat_service.clear_history(user.id)
    return {"message": "Chat cleared"}
