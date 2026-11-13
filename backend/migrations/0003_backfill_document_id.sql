-- ============================================================
-- Migration 0003: Backfill embeddings.document_id + enforce the link
-- ============================================================
-- Why: before commit 5312943, a failed `documents` insert was swallowed and
-- chunks were stored with document_id = NULL. Six such legacy chunks exist,
-- none of which has a documents row. This migration:
--   1. creates one documents row per orphaned (user_id, file_url),
--   2. links every orphaned document chunk to its documents row,
--   3. adds a CHECK so a document chunk can never again be stored unlinked.
-- Notes and memories (source_type 'note' / 'memory') stay document_id = NULL by design.
-- Safe to re-run: every step is idempotent.

begin;

-- 1. Create documents rows for orphaned chunks that have no matching documents row.
insert into public.documents (user_id, filename, description, file_url, status, created_at)
select
  o.user_id,
  -- storage path is "<user_id>/<epoch>_<filename>": keep the part after the first "_"
  coalesce(nullif(regexp_replace(split_part(o.file_url, '/', -1), '^[0-9]+_', ''), ''), 'legacy-document'),
  coalesce(o.context, 'Legacy upload (backfilled by migration 0003)'),
  o.file_url,
  'processed',
  o.first_seen
from (
  select e.user_id, e.file_url, min(e.context) as context, min(e.created_at) as first_seen
  from public.embeddings e
  where e.source_type = 'document'
    and e.document_id is null
    and e.file_url is not null
  group by e.user_id, e.file_url
) o
where not exists (
  select 1 from public.documents d
  where d.user_id = o.user_id and d.file_url = o.file_url
);

-- 2. Link orphaned chunks to their documents row (same user, same file_url).
update public.embeddings e
set document_id = d.id
from public.documents d
where e.source_type = 'document'
  and e.document_id is null
  and e.user_id = d.user_id
  and e.file_url = d.file_url;

-- 3. Enforce at the database level: document chunks must be linked.
-- (Conditional add instead of DROP + ADD: same result, re-runnable, and no
--  "destructive operation" prompt in the Supabase SQL Editor.)
do $$
begin
  if not exists (
    select 1 from pg_constraint where conname = 'embeddings_document_link_chk'
  ) then
    alter table public.embeddings
      add constraint embeddings_document_link_chk
      check (source_type <> 'document' or document_id is not null);
  end if;
end $$;

commit;

-- Verification (should return 0):
-- select count(*) from public.embeddings where source_type = 'document' and document_id is null;

-- Refresh PostgREST schema cache
NOTIFY pgrst, 'reload schema';
