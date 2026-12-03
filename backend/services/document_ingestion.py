"""
Document ingestion pipeline: pending row -> storage -> text -> chunks -> embeddings -> processed.

The router creates the 'pending' row and answers at once; process_document
then runs as a background task and the UI polls the row's status.

The router (routers/documents.py) only handles HTTP. Everything that touches
Supabase or the embedding model for an upload lives here, in small steps.

Invariant enforced here AND in the database (migration 0003):
every embeddings row with source_type='document' carries the documents.id
it came from. A chunk without that link is never reported as "processed".
"""
import io
import logging
import time

import pdfplumber

from services.supabase_client import supabase
from services.embeddings import generate_embedding
from services.upload_rules import UploadRejected, storage_path_for
from utils.text_splitter import split_text

logger = logging.getLogger(__name__)

STORAGE_BUCKET = "documents"
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200


class DocumentLinkError(Exception):
    """Raised when inserted chunks do not carry the expected document_id."""


def create_pending_document(user_id: str, filename: str, description: str,
                            size_bytes: int, mime_type: str) -> str:
    """
    Insert a documents row with status='pending' and return its id.
    Raises RuntimeError if Supabase returns no row. We never continue without an id,
    because that was the original bug: chunks were stored with document_id = NULL.
    """
    res = supabase.table("documents").insert({
        "user_id": user_id,
        "filename": filename,
        "description": description,
        "size_bytes": size_bytes,
        "mime_type": mime_type,
        "status": "pending",
    }).execute()
    if not res.data:
        raise RuntimeError("Failed to create document record in documents table")
    return res.data[0]["id"]


def upload_to_storage(user_id: str, ext: str, file_bytes: bytes, mime_type: str) -> str:
    """
    Upload the raw file to the PRIVATE bucket under a generated name and return
    its path (<user_id>/<uuid><ext>). Files are only ever served through
    short-lived signed URLs (services/documents_service.signed_file_url).
    """
    path = storage_path_for(user_id, ext)
    supabase.storage.from_(STORAGE_BUCKET).upload(
        path=path,
        file=file_bytes,
        file_options={"content-type": mime_type},
    )
    return path


def extract_text(file_bytes: bytes, mime_type: str, filename: str) -> str:
    """
    Get plain text from the file: pdfplumber for PDFs, UTF-8 decode for everything else.
    Raises UploadRejected if a PDF cannot be parsed (the router turns that into HTTP 422).
    """
    if mime_type == "application/pdf":
        try:
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                text = "\n".join(page.extract_text() or "" for page in pdf.pages).strip()
        except Exception as pdf_err:
            raise UploadRejected("This PDF could not be read.") from pdf_err
    else:
        text = file_bytes.decode("utf-8", errors="ignore").strip()

    return text or f"File: {filename} (No extractable text found)"


def build_chunk_rows(user_id: str, document_id: str, text: str, description: str) -> list[dict]:
    """
    Split text into overlapping chunks and embed each one.

    Purpose: turn one document into rows ready for the embeddings table.
    Inputs:  extracted text, plus the owning user_id and document_id.
    Outputs: list of dicts, each with document_id set (never None).
    Model:   FastEmbed BAAI/bge-small-en-v1.5 (384-dim), runs locally.
    Cost:    $0 (no API call); about 90 ms of CPU per chunk.
    """
    chunks = split_text(text, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    rows = []
    for i, chunk_text in enumerate(chunks):
        content = f"Context: {description}\nChunk {i+1}/{len(chunks)}\nContent:\n{chunk_text}"
        rows.append({
            "user_id": user_id,
            "document_id": document_id,
            "content": content,
            "embedding": generate_embedding(content),
            "source_type": "document",
            "context": description,
        })
    return rows


def insert_chunks(rows: list[dict], document_id: str) -> int:
    """
    Insert chunk rows and verify that every returned row is linked to document_id.
    Returns the number of rows stored. Raises DocumentLinkError on any mismatch,
    so a missing link can never be reported as a successful upload.
    """
    if not rows:
        return 0
    res = supabase.table("embeddings").insert(rows).execute()
    stored = res.data or []
    bad = [r.get("id") for r in stored if r.get("document_id") != document_id]
    if len(stored) != len(rows) or bad:
        raise DocumentLinkError(
            f"Chunk link check failed: expected {len(rows)} rows with document_id={document_id}, "
            f"got {len(stored)} rows, {len(bad)} with wrong/NULL document_id"
        )
    return len(stored)


def mark_processed(document_id: str, storage_path: str, size_bytes: int) -> None:
    """Set the documents row to status='processed' once its chunks are stored and linked."""
    supabase.table("documents").update({
        "status": "processed",
        "storage_path": storage_path,
        "size_bytes": size_bytes,
    }).eq("id", document_id).execute()


def mark_failed(document_id: str, error: Exception) -> None:
    """Set the documents row to status='failed' with the error text. Never raises."""
    try:
        supabase.table("documents").update({
            "status": "failed",
            # Users see this text, so keep it generic; details go to the server log.
            "error_message": str(error) if isinstance(error, UploadRejected) else "Processing failed. Please try again.",
        }).eq("id", document_id).execute()
    except Exception as upd_err:
        logger.error(f"Failed to mark document {document_id} as failed: {upd_err}")


def process_document(user_id: str, document_id: str, filename: str, file_bytes: bytes,
                     ext: str, mime_type: str, description: str) -> None:
    """
    The slow part of an upload, run as a FastAPI background task AFTER the
    HTTP response (status 'pending') has been sent:
    storage -> text -> chunks + embeddings -> status 'processed' (or 'failed').
    Never raises: failures are recorded on the documents row for the UI to show.

    Model: FastEmbed BAAI/bge-small-en-v1.5 (local), ~90 ms per chunk, $0.
    """
    started = time.monotonic()
    try:
        storage_path = upload_to_storage(user_id, ext, file_bytes, mime_type)
        text = extract_text(file_bytes, mime_type, filename)
        rows = build_chunk_rows(user_id, document_id, text, description)
        chunk_count = insert_chunks(rows, document_id)
        mark_processed(document_id, storage_path, len(file_bytes))
    except Exception as err:
        logger.error(f"Ingestion failed | document_id={document_id}", exc_info=True)
        mark_failed(document_id, err)
        return
    logger.info("document processed", extra={"fields": {
        "document_id": document_id, "chunks": chunk_count, "bytes": len(file_bytes),
        "seconds": round(time.monotonic() - started, 2)}})
