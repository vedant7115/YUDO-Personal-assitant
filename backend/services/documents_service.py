"""
Read/delete operations on uploaded documents (upload lives in document_ingestion.py).
Every function is scoped to user_id.
"""
import logging

from services.supabase_client import supabase
from services.document_ingestion import STORAGE_BUCKET

logger = logging.getLogger(__name__)

PUBLIC_PREFIX = f"/storage/v1/object/public/{STORAGE_BUCKET}/"


class DocumentNotFound(Exception):
    """Raised when the document does not exist or belongs to another user."""


SIGNED_URL_SECONDS = 300  # a file link works for 5 minutes


def storage_path_from_url(file_url: str | None) -> str | None:
    """Turn an old public file URL (rows uploaded before migration 0007) into its bucket path."""
    if not file_url or PUBLIC_PREFIX not in file_url:
        return None
    return file_url.split(PUBLIC_PREFIX, 1)[1]


def _path_of(row: dict) -> str | None:
    return row.get("storage_path") or storage_path_from_url(row.get("file_url"))


def signed_file_url(user_id: str, document_id: str) -> str:
    """
    A 5-minute signed link to the user's own file. Raises DocumentNotFound if
    the document is missing, has no file, or belongs to someone else.
    """
    rows = supabase.table("documents").select("id, storage_path, file_url")         .eq("id", document_id).eq("user_id", user_id).execute().data
    path = _path_of(rows[0]) if rows else None
    if not path:
        raise DocumentNotFound(document_id)
    res = supabase.storage.from_(STORAGE_BUCKET).create_signed_url(path, SIGNED_URL_SECONDS)
    return res.get("signedURL") or res.get("signedUrl")


def count_documents(user_id: str) -> int:
    """Number of documents (not chunks) the user has uploaded successfully."""
    res = supabase.table("documents").select("id", count="exact") \
        .eq("user_id", user_id).eq("status", "processed").execute()
    return res.count or 0


def delete_document(user_id: str, document_id: str) -> None:
    """
    Delete a document: its file in Storage, its documents row, and (via the
    ON DELETE CASCADE foreign key) all of its embedding chunks.
    """
    rows = supabase.table("documents").select("id, storage_path, file_url") \
        .eq("id", document_id).eq("user_id", user_id).execute().data
    if not rows:
        raise DocumentNotFound(document_id)

    path = _path_of(rows[0])
    if path:
        try:
            supabase.storage.from_(STORAGE_BUCKET).remove([path])
        except Exception as e:  # file already gone should not block deleting the record
            logger.warning(f"Storage remove failed for {path}: {e}")

    supabase.table("documents").delete().eq("id", document_id).eq("user_id", user_id).execute()
    logger.info(f"Document deleted | document_id={document_id} | user={user_id}")
