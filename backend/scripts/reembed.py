"""
One-off data migration: fill embeddings.embedding_384 (migration 0008) for every
row, from the text already stored in embeddings.content.

Run from backend/ AFTER migration 0008 and BEFORE migration 0009:
    python scripts/reembed.py

Safe to re-run: it only touches rows whose embedding_384 is still NULL.
Model: FastEmbed BAAI/bge-small-en-v1.5, local, $0. About 90 ms per row.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv

load_dotenv(".env")

from services.embeddings import EMBEDDING_DIMS, get_embedding_model  # noqa: E402
from services.supabase_client import supabase  # noqa: E402

PAGE = 50


def rows_left() -> int:
    return supabase.table("embeddings").select("id", count="exact").is_("embedding_384", "null").limit(1).execute().count


def main() -> None:
    model = get_embedding_model()
    start, done = time.time(), 0
    print(f"rows to re-embed: {rows_left()}")
    while True:
        rows = supabase.table("embeddings").select("id, content").is_("embedding_384", "null").limit(PAGE).execute().data
        if not rows:
            break
        vectors = list(model.embed([r["content"] or "" for r in rows]))
        for row, vec in zip(rows, vectors):
            assert len(vec) == EMBEDDING_DIMS
            supabase.table("embeddings").update({"embedding_384": vec.tolist()}).eq("id", row["id"]).execute()
        done += len(rows)
        print(f"re-embedded {done} rows")
    print(f"finished in {time.time() - start:.1f} s | rows left: {rows_left()}")


if __name__ == "__main__":
    main()
