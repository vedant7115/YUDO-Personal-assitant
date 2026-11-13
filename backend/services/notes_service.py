"""
Notes live in the embeddings table with source_type='note'.
Every function here is scoped to user_id, so a user can only touch their own notes.
"""
from services.supabase_client import supabase
from services.gemini_service import generate_embedding


class NoteNotFound(Exception):
    """Raised when the note does not exist or belongs to another user."""


def update_note(user_id: str, note_id: str, content: str) -> dict:
    """
    Replace a note's text and re-embed it so search reflects the new wording.

    Inputs:  user_id, note_id, new content.
    Outputs: {"id", "content"} of the updated note.
    Model:   FastEmbed BAAI/bge-base-en-v1.5 (local).
    Cost:    $0; ~50-150 ms CPU for the new embedding.
    """
    res = supabase.table("embeddings").update({
        "content": content,
        "embedding": generate_embedding(content),
    }).eq("id", note_id).eq("user_id", user_id).eq("source_type", "note").execute()
    if not res.data:
        raise NoteNotFound(note_id)
    return {"id": res.data[0]["id"], "content": res.data[0]["content"]}


def delete_note(user_id: str, note_id: str) -> None:
    """Delete one of the user's notes. Raises NoteNotFound if nothing was deleted."""
    res = supabase.table("embeddings").delete() \
        .eq("id", note_id).eq("user_id", user_id).eq("source_type", "note").execute()
    if not res.data:
        raise NoteNotFound(note_id)
