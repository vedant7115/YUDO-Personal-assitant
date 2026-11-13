from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from services.supabase_client import supabase
from services.gemini_service import generate_response
from services.hybrid_search import hybrid_search, rerank_candidates
from services.document_ingestion import ingest_document
from services.documents_service import delete_document, DocumentNotFound
from middleware.auth import get_current_user
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/documents", tags=["Documents"])


def format_file_size(size_bytes: int) -> str:
    """Format bytes into human-readable string (e.g. 15.1 MB, 420 KB)."""
    try:
        size = float(size_bytes)
    except (ValueError, TypeError):
        return "Unknown"

    if size <= 0:
        return "0 B"
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024.0:
            return f"{size:.1f} {unit}" if unit != 'B' else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} TB"


@router.post("/upload-document")
async def upload_document(
    file: UploadFile = File(...),
    context: str = Form(""),
    type: str = Form(""),
    user=Depends(get_current_user)
):
    """
    HTTP entry point for uploads. The pipeline (pending row -> storage -> text ->
    chunks linked by document_id -> processed/failed) lives in
    services/document_ingestion.ingest_document.
    """
    file_bytes = await file.read()
    description = context or type or "Uploaded document"

    try:
        result = ingest_document(
            user_id=user.id,
            filename=file.filename,
            file_bytes=file_bytes,
            mime_type=file.content_type,
            description=description,
        )
    except ValueError as err:
        raise HTTPException(status_code=422, detail=f"Document extraction failed: {err}")
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"Document processing failed: {err}")

    return {
        "message": "Document processed and indexed successfully",
        **result,
        "size": format_file_size(result["size_bytes"]),
    }


@router.delete("/{document_id}")
async def remove_document(document_id: str, user=Depends(get_current_user)):
    """Delete a document, its stored file, and all of its search chunks."""
    try:
        delete_document(user.id, document_id)
    except DocumentNotFound:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"message": "Document deleted"}


@router.get("/list-documents")
async def list_documents(user=Depends(get_current_user)):
    """
    Retrieve all uploaded documents for the user from the primary documents table.
    Falls back gracefully to embeddings table if documents table is empty/unmigrated.
    """
    # 1. Try querying primary documents table
    try:
        response = supabase.table("documents") \
            .select("*") \
            .eq("user_id", user.id) \
            .order("created_at", desc=True) \
            .execute()
        
        if response.data and len(response.data) > 0:
            docs = []
            for row in response.data:
                size_bytes = row.get("size_bytes", 0)
                created_at = row.get("created_at", "")
                date_str = created_at.split("T")[0] if "T" in created_at else created_at
                docs.append({
                    "id": row["id"],
                    "name": row.get("filename") or "Unknown Document",
                    "description": row.get("description", ""),
                    "size": format_file_size(size_bytes),
                    "size_bytes": size_bytes,
                    "status": row.get("status", "processed"),
                    "error_message": row.get("error_message"),
                    "date": date_str,
                    "url": row.get("file_url", "")
                })
            return docs
    except Exception as e:
        logger.warning(f"Could not read from documents table, falling back: {e}")

    # 2. Fallback to embeddings records for backwards compatibility
    response = supabase.table("embeddings") \
        .select("id, file_url, context, created_at") \
        .eq("user_id", user.id) \
        .eq("source_type", "document") \
        .order("created_at", desc=True) \
        .execute()

    docs = []
    seen_urls = set()
    for row in response.data or []:
        file_url = row.get("file_url", "")
        if not file_url or file_url in seen_urls:
            continue
        seen_urls.add(file_url)
        storage_filename = file_url.split("/")[-1]
        display_name = storage_filename.split("_", 1)[-1] if "_" in storage_filename else storage_filename
        created_at = row.get("created_at", "")
        date_str = created_at.split("T")[0] if "T" in created_at else created_at
        docs.append({
            "id": row["id"],
            "name": display_name or "Unknown Document",
            "description": row.get("context", ""),
            "size": "Unknown",
            "size_bytes": 0,
            "status": "processed",
            "date": date_str,
            "url": file_url
        })

    return docs


@router.get("/search-document")
async def search_document(query: str, user=Depends(get_current_user)):
    """
    Hybrid semantic + keyword search over documents with LLM re-ranking.
    """
    if not query:
        raise HTTPException(status_code=400, detail="Query is required")

    # 1. Hybrid Search (pgvector cosine + keyword full-text via RRF)
    candidates = await hybrid_search(query=query, user_id=user.id, source_type="document", match_count=8)

    if not candidates:
        return {"answer": "I couldn't find relevant documents for your query.", "matches": []}

    # 2. Re-rank Step using Groq (logged in agent_logs)
    reranked_matches = await rerank_candidates(query=query, candidates=candidates, user_id=user.id, top_k=5)

    # 3. Grounded generation using re-ranked context
    context_text = "\n---\n".join(m.get("content", "") for m in reranked_matches)
    answer = generate_response(query, context_text)

    return {"answer": answer, "matches": reranked_matches}

