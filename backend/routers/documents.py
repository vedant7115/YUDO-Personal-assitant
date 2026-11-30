"""
HTTP routes for documents. Rules for what may be uploaded live in
services/upload_rules.py, the pipeline in services/document_ingestion.py and
read/delete/signed links in services/documents_service.py.
"""
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from middleware.auth import get_current_user
from services import limits
from services.document_ingestion import ingest_document
from services.documents_service import DocumentNotFound, delete_document, signed_file_url, SIGNED_URL_SECONDS
from services.rate_limit import UPLOAD_PER_USER, limiter, user_or_ip
from services.supabase_client import supabase
from services.upload_rules import MAX_UPLOAD_BYTES, UploadRejected, check_upload_file, display_name

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/documents", tags=["Documents"])


def format_file_size(size_bytes: int) -> str:
    """Format bytes into a human-readable string (e.g. 15.1 MB, 420 KB)."""
    try:
        size = float(size_bytes)
    except (ValueError, TypeError):
        return "Unknown"
    if size <= 0:
        return "0 B"
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024.0:
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} TB"


@router.post("/upload-document")
@limiter.limit(UPLOAD_PER_USER, key_func=user_or_ip)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    context: str = Form("", max_length=300),
    type: str = Form("", max_length=50),
    user=Depends(get_current_user),
):
    """
    Check the file (size, type, magic bytes), check the plan's storage cap,
    then run the ingestion pipeline.
    """
    file_bytes = await file.read(MAX_UPLOAD_BYTES + 1)  # never read more than the limit
    try:
        ext, mime_type = check_upload_file(file.filename, file_bytes)
    except UploadRejected as err:
        raise HTTPException(status_code=422, detail=str(err))
    limits.check_upload(user.id, len(file_bytes))  # raises LimitReached -> HTTP 402

    try:
        result = ingest_document(
            user_id=user.id,
            filename=display_name(file.filename),
            file_bytes=file_bytes,
            ext=ext,
            mime_type=mime_type,
            description=context or type or "Uploaded document",
        )
    except UploadRejected as err:  # our own safe messages, e.g. "This PDF could not be read."
        raise HTTPException(status_code=422, detail=str(err))

    return {"message": "Document processed and indexed successfully", **result,
            "size": format_file_size(result["size_bytes"])}


@router.get("/{document_id}/file")
def document_file(document_id: str, user=Depends(get_current_user)):
    """A short-lived signed link to the user's own file (the bucket is private)."""
    try:
        return {"url": signed_file_url(user.id, document_id), "expires_in": SIGNED_URL_SECONDS}
    except DocumentNotFound:
        raise HTTPException(status_code=404, detail="Document not found")


@router.delete("/{document_id}")
def remove_document(document_id: str, user=Depends(get_current_user)):
    """Delete a document, its stored file, and all of its search chunks."""
    try:
        delete_document(user.id, document_id)
    except DocumentNotFound:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"message": "Document deleted"}


@router.get("/list-documents")
def list_documents(user=Depends(get_current_user)):
    """The user's documents, newest first. Files are opened via /{id}/file."""
    rows = supabase.table("documents").select("*").eq("user_id", user.id) \
        .order("created_at", desc=True).execute().data or []
    return [{
        "id": row["id"],
        "name": row.get("filename") or "Unknown Document",
        "description": row.get("description", ""),
        "size": format_file_size(row.get("size_bytes", 0)),
        "size_bytes": row.get("size_bytes", 0),
        "status": row.get("status", "processed"),
        "error_message": row.get("error_message"),
        "date": (row.get("created_at") or "").split("T")[0],
        "has_file": bool(row.get("storage_path") or row.get("file_url")),
    } for row in rows]
