from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from services.supabase_client import supabase
from services.embeddings import generate_embedding
from middleware.auth import get_current_user

router = APIRouter(prefix="/api/memory", tags=["Memory"])


class MemoryRequest(BaseModel):
    memory: str


@router.post("/add-memory")
async def add_memory(request: MemoryRequest, user=Depends(get_current_user)):
    """
    Stores a life event or memory as an embedding for later retrieval.
    e.g. "My Cisco course ends tomorrow" or "Friend's birthday is on the 12th"
    """
    if not request.memory:
        raise HTTPException(status_code=400, detail="Memory content is required")

    embedding = generate_embedding(request.memory)

    supabase.table("embeddings").insert({
        "user_id": user.id,
        "content": request.memory,
        "embedding": embedding,
        "source_type": "memory"
    }).execute()

    return {"message": "Memory added successfully"}
