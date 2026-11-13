# YUDO — Decision Log

One entry per phase: what changed, why, trade-offs, and a 60-second interview explanation.

---

## Phase 2 — Document linking + real hybrid search (2026-11-13)

### What
1. **Root cause of `embeddings.document_id` = NULL.** Before commit `5312943`,
   `upload_document` wrapped the `documents` insert in `try/except`, logged a
   warning on failure, and only attached `document_id` to chunks `if document_id:`.
   When that insert failed (PostgREST had not picked up the new table yet), chunks
   were stored unlinked and the upload still reported success. In the live DB, all
   6 NULL document chunks predate that commit and none has a `documents` row. The one
   upload after the fix was linked. The 14 `note` rows are NULL by design.
2. **Ingestion moved out of the router** into `services/document_ingestion.py`
   (`create_pending_document → upload_to_storage → extract_text → build_chunk_rows →
   insert_chunks → mark_processed/mark_failed`). The router now only does HTTP.
3. **Link guard.** `insert_chunks` checks that every returned row has the expected
   `document_id`. If not, it raises `DocumentLinkError` and the document is marked
   `failed`. A missing link can no longer be reported as `processed`.
4. **Migration 0003** creates `documents` rows for orphaned chunks, backfills
   `document_id` by `(user_id, file_url)`, and adds
   `CHECK (source_type <> 'document' OR document_id IS NOT NULL)`.
5. **Chat retrieval now uses the `hybrid_match_embeddings` RPC.** Before, it used the
   vector-only `match_embeddings` plus an `ILIKE` on the first keyword, merged in Python
   (RRF). The `fts` column and the RPC from migration 0002 were dead code.
6. The re-rank prompt moved to `prompts/rerank.py`. LLM and embedding functions got
   docstrings with model and cost. `main.py` now configures logging so `services.*`
   INFO lines are visible.

### Verification (real output, 2026-11-13)
- Server started fresh with `--reload` (boot log: `Commit: 3f9cd90`).
- Real `POST /api/documents/upload-document` with the user's JWT:
  - `documents.id = e9f454ef-1786-4915-86bf-b7d0f32dc21e`, `status = processed`, `size_bytes = 169`
  - `embeddings.id = 6252c60c-…`, `document_id = e9f454ef-…` (matches)
  - log: `Document ingested | document_id=e9f454ef-… | chunks=1`
- Real `POST /api/agent/chat` "What is the Zephyr launch code?":
  - log: `POST …/rest/v1/rpc/hybrid_match_embeddings "HTTP/2 200 OK"` and
    `hybrid_match_embeddings called | … | results=8 | top_doc_ids=['e9f454ef-…', None, '06b1b166-…']`
  - answer: `ZEPHYR-7Q-PHASE2`. The top chunk has `similarity 0.567`, `rerank_score 10`, `document_id e9f454ef-…`.
- **Migration 0003 applied** (SQL Editor, 2026-11-13). The first two attempts didn't take
  effect. The likely cause is the editor's "destructive operation" prompt, triggered by
  `DROP CONSTRAINT`. The file now adds the constraint conditionally in a `DO` block.
  - Editor result: `unlinked_document_chunks = 0`, `documents_rows = 8`, `constraint_exists = 1`
  - Checked from the backend: all 8 document chunks resolve to a `documents` row (6 backfilled,
    including the .pptx uploaded twice under two storage URLs, plus `project_orion_spec.txt`
    and `zephyr_phase2_test.txt`).
  - Probe insert of an unlinked document chunk → rejected:
    `violates check constraint "embeddings_document_link_chk"` (code 23514).

### Trade-offs
- **Fusion in SQL (weighted sum) vs. Python RRF.** One round trip, and it uses the GIN
  index and real `websearch_to_tsquery` over all words instead of an `ILIKE` on one
  word. Cost: raw `ts_rank_cd` and cosine scores live on different scales, so the
  0.7/0.3 weights need tuning. RRF is scale-free, so it could move into the SQL later.
- **CHECK constraint plus app guard vs. app guard only.** The DB rule protects against
  any future code path (scripts, other services). The app guard gives a clear error
  and marks the document `failed`. Belt and braces.
- **Backfill by `file_url`.** Every legacy chunk stored its storage URL, so it is a
  reliable key. Legacy `documents` rows get `size_bytes = 0` and a filename parsed
  from the URL, because the original size was never recorded.
- **Re-rank still costs one LLM call per chat** (~$0.0001–0.0002, logged to `agent_logs`).
  Kept because it promoted the right chunk (10 vs. 0) over keyword-similar distractors.

### 60-second interview explanation
"Uploads create a `documents` row, then split the file into chunks and store each
chunk's embedding with a foreign key back to that document. We found every chunk had a
NULL key. The old code swallowed the error when the documents insert failed and kept
going, so uploads looked successful but were orphaned. I made that impossible in two
places: the ingestion service now verifies every inserted chunk carries the right
`document_id` and marks the document failed otherwise, and a CHECK constraint in
Postgres rejects unlinked document chunks outright. A migration backfills the old rows.
I also found our 'hybrid search' wasn't really hybrid: it did vector search plus an
ILIKE on one word. Now chat calls a single Postgres function that runs pgvector cosine
similarity and full-text search together and fuses the scores. An LLM re-ranker then
picks the top five, and its token cost is logged per call. I proved it with a real
upload and a real chat request, showing the DB rows and the RPC log line."
