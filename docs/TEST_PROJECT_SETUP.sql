-- YUDO TEST PROJECT SETUP: run this ONCE in the SQL Editor of the SEPARATE test project.
-- Never run it on production. Generated from schema.sql + migrations 0001-0009.

-- ============================================================
-- YUDO – Complete Database Schema for Supabase
-- Copy this ENTIRE file and paste into Supabase SQL Editor
-- Then click RUN
-- ============================================================

-- Step 1: Enable pgvector
create extension if not exists vector;

-- ============================================================
-- DOCUMENTS TABLE (File & Upload Management)
-- ============================================================
create table if not exists public.documents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  filename text not null,
  description text default '',
  file_url text,
  size_bytes bigint default 0,
  mime_type text,
  status text not null default 'pending' check (status in ('pending', 'processed', 'failed')),
  error_message text,
  created_at timestamptz default now() not null
);

create index if not exists documents_user_created_idx
  on public.documents (user_id, created_at desc);

alter table public.documents enable row level security;

drop policy if exists "documents_select" on public.documents;
drop policy if exists "documents_insert" on public.documents;
drop policy if exists "documents_update" on public.documents;
drop policy if exists "documents_delete" on public.documents;

create policy "documents_select" on public.documents
  for select using (auth.uid() = user_id);
create policy "documents_insert" on public.documents
  for insert with check (auth.uid() = user_id);
create policy "documents_update" on public.documents
  for update using (auth.uid() = user_id);
create policy "documents_delete" on public.documents
  for delete using (auth.uid() = user_id);

-- ============================================================
-- EMBEDDINGS TABLE (Core AI Memory / RAG)
-- ============================================================
create table if not exists public.embeddings (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  document_id uuid references public.documents(id) on delete cascade,
  content text not null,
  embedding vector(768),
  source_type text not null check (source_type in ('document', 'memory', 'note')),
  file_url text,
  context text,
  created_at timestamptz default now() not null
);

create index if not exists embeddings_hnsw_idx
  on public.embeddings using hnsw (embedding vector_cosine_ops);

create index if not exists embeddings_user_source_idx
  on public.embeddings (user_id, source_type);

create index if not exists embeddings_document_id_idx
  on public.embeddings (document_id);

alter table public.embeddings enable row level security;

drop policy if exists "embeddings_select" on public.embeddings;
drop policy if exists "embeddings_insert" on public.embeddings;
drop policy if exists "embeddings_update" on public.embeddings;
drop policy if exists "embeddings_delete" on public.embeddings;

create policy "embeddings_select" on public.embeddings
  for select using (auth.uid() = user_id);
create policy "embeddings_insert" on public.embeddings
  for insert with check (auth.uid() = user_id);
create policy "embeddings_update" on public.embeddings
  for update using (auth.uid() = user_id);
create policy "embeddings_delete" on public.embeddings
  for delete using (auth.uid() = user_id);


-- ============================================================
-- match_embeddings FUNCTION (vector similarity search)
-- ============================================================
create or replace function public.match_embeddings (
  query_embedding vector(768),
  match_threshold float,
  match_count int,
  p_user_id uuid,
  p_source_type text default null
)
returns table (
  id uuid,
  content text,
  source_type text,
  file_url text,
  context text,
  similarity float
)
language sql stable
as $$
  select
    e.id,
    e.content,
    e.source_type,
    e.file_url,
    e.context,
    1 - (e.embedding <=> query_embedding) as similarity
  from public.embeddings e
  where e.user_id = p_user_id
    and (p_source_type is null or e.source_type = p_source_type)
    and 1 - (e.embedding <=> query_embedding) > match_threshold
  order by e.embedding <=> query_embedding
  limit match_count;
$$;

-- ============================================================
-- TIMELINE TABLE
-- ============================================================
create table if not exists public.timeline (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  event_title text not null,
  description text default '',
  event_date date not null,
  created_at timestamptz default now()
);

create index if not exists timeline_user_idx on public.timeline (user_id);
alter table public.timeline enable row level security;

drop policy if exists "timeline_all" on public.timeline;
create policy "timeline_all" on public.timeline
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- ============================================================
-- GOALS TABLE
-- ============================================================
create table if not exists public.goals (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  goal_title text not null,
  description text default '',
  status text not null default 'pending'
    check (status in ('pending', 'in-progress', 'completed')),
  deadline date,
  created_at timestamptz default now()
);

create index if not exists goals_user_idx on public.goals (user_id);
alter table public.goals enable row level security;

drop policy if exists "goals_all" on public.goals;
create policy "goals_all" on public.goals
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- ============================================================
-- JOURNAL TABLE
-- ============================================================
create table if not exists public.journal (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  entry_text text not null,
  date date not null default current_date,
  mood text default 'neutral',
  created_at timestamptz default now()
);

create index if not exists journal_user_idx on public.journal (user_id);
alter table public.journal enable row level security;

drop policy if exists "journal_all" on public.journal;
create policy "journal_all" on public.journal
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- ============================================================
-- AGENT_LOGS TABLE (Per-call Cost and Latency Tracking)
-- ============================================================
create table if not exists public.agent_logs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  created_at timestamptz default now() not null,
  conversation_turn text,        -- the user's original message
  iteration integer,             -- which loop iteration this call was (1-5)
  tools_called jsonb,            -- names/args of any tools invoked this call
  model text not null,
  input_tokens integer,
  output_tokens integer,
  estimated_cost_usd numeric(10,6),
  latency_ms integer,
  status text not null,          -- 'success' | 'error'
  error_message text
);

create index if not exists agent_logs_user_created_idx
  on public.agent_logs (user_id, created_at desc);

alter table public.agent_logs enable row level security;

drop policy if exists "agent_logs_select" on public.agent_logs;
drop policy if exists "agent_logs_insert" on public.agent_logs;

create policy "agent_logs_select" on public.agent_logs
  for select using (auth.uid() = user_id);

create policy "agent_logs_insert" on public.agent_logs
  for insert with check (auth.uid() = user_id);

-- ============================================================
-- Done! All tables created successfully.
-- ============================================================


-- ===== migrations/0001_agent_logs.sql =====
-- Migration 0001: Create agent_logs table for cost and latency observability
create table if not exists public.agent_logs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  created_at timestamptz default now() not null,
  conversation_turn text,        -- the user's original message
  iteration integer,             -- which loop iteration this call was (1-5)
  tools_called jsonb,            -- names/args of any tools invoked this call
  model text not null,
  input_tokens integer,
  output_tokens integer,
  estimated_cost_usd numeric(10,6),
  latency_ms integer,
  status text not null,          -- 'success' | 'error'
  error_message text
);

create index if not exists agent_logs_user_created_idx
  on public.agent_logs (user_id, created_at desc);

alter table public.agent_logs enable row level security;

drop policy if exists "agent_logs_select" on public.agent_logs;
drop policy if exists "agent_logs_insert" on public.agent_logs;

create policy "agent_logs_select" on public.agent_logs
  for select using (auth.uid() = user_id);

create policy "agent_logs_insert" on public.agent_logs
  for insert with check (auth.uid() = user_id);

NOTIFY pgrst, 'reload schema';

-- ===== migrations/0002_documents_and_hybrid_search.sql =====
-- ============================================================
-- Migration 0002: Documents Table, Foreign Key & Hybrid Search
-- ============================================================

-- 1. Create real documents table
create table if not exists public.documents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  filename text not null,
  description text default '',
  file_url text,
  size_bytes bigint default 0,
  mime_type text,
  status text not null default 'pending' check (status in ('pending', 'processed', 'failed')),
  error_message text,
  created_at timestamptz default now() not null
);

create index if not exists documents_user_created_idx
  on public.documents (user_id, created_at desc);

alter table public.documents enable row level security;

drop policy if exists "documents_select" on public.documents;
drop policy if exists "documents_insert" on public.documents;
drop policy if exists "documents_update" on public.documents;
drop policy if exists "documents_delete" on public.documents;

create policy "documents_select" on public.documents
  for select using (auth.uid() = user_id);

create policy "documents_insert" on public.documents
  for insert with check (auth.uid() = user_id);

create policy "documents_update" on public.documents
  for update using (auth.uid() = user_id);

create policy "documents_delete" on public.documents
  for delete using (auth.uid() = user_id);

-- 2. Link embeddings to documents table via document_id foreign key
alter table public.embeddings 
  add column if not exists document_id uuid references public.documents(id) on delete cascade;

create index if not exists embeddings_document_id_idx 
  on public.embeddings (document_id);

-- 3. Hybrid search: Full Text Search (tsvector + GIN index) on embeddings content
alter table public.embeddings 
  add column if not exists fts tsvector 
  generated always as (to_tsvector('english', content)) stored;

create index if not exists embeddings_fts_idx 
  on public.embeddings using gin (fts);

-- 4. Hybrid Match RPC combining Vector Cosine Similarity and Full-Text Search
create or replace function public.hybrid_match_embeddings(
  query_text text,
  query_embedding vector(768),
  match_count int,
  p_user_id uuid,
  p_source_type text default null,
  full_text_weight float default 0.3,
  semantic_weight float default 0.7
)
returns table (
  id uuid,
  document_id uuid,
  content text,
  source_type text,
  file_url text,
  context text,
  similarity float
)
language sql stable
as $$
  with semantic_search as (
    select
      e.id,
      e.document_id,
      e.content,
      e.source_type,
      e.file_url,
      e.context,
      1 - (e.embedding <=> query_embedding) as sem_score
    from public.embeddings e
    where e.user_id = p_user_id
      and (p_source_type is null or e.source_type = p_source_type)
      and 1 - (e.embedding <=> query_embedding) > 0.2
    order by e.embedding <=> query_embedding
    limit match_count * 2
  ),
  keyword_search as (
    select
      e.id,
      e.document_id,
      e.content,
      e.source_type,
      e.file_url,
      e.context,
      ts_rank_cd(e.fts, websearch_to_tsquery('english', query_text)) as fts_score
    from public.embeddings e
    where e.user_id = p_user_id
      and (p_source_type is null or e.source_type = p_source_type)
      and e.fts @@ websearch_to_tsquery('english', query_text)
    order by fts_score desc
    limit match_count * 2
  )
  select
    coalesce(s.id, k.id) as id,
    coalesce(s.document_id, k.document_id) as document_id,
    coalesce(s.content, k.content) as content,
    coalesce(s.source_type, k.source_type) as source_type,
    coalesce(s.file_url, k.file_url) as file_url,
    coalesce(s.context, k.context) as context,
    (coalesce(s.sem_score, 0.0) * semantic_weight + coalesce(k.fts_score, 0.0) * full_text_weight) as similarity
  from semantic_search s
  full outer join keyword_search k on s.id = k.id
  order by similarity desc
  limit match_count;
$$;

-- Refresh PostgREST schema cache
NOTIFY pgrst, 'reload schema';

-- ===== migrations/0003_backfill_document_id.sql =====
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

-- ===== migrations/0004_chat_messages.sql =====
-- ============================================================
-- Migration 0004: Chat history
-- ============================================================
-- One row per chat message, so the conversation survives a refresh and the
-- agent can see the last few turns. `sources` holds the notes/documents an
-- answer was based on: [{id, source_type, document_id, label, file_url}].

create table if not exists public.chat_messages (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  sources jsonb not null default '[]'::jsonb,
  created_at timestamptz default now() not null
);

create index if not exists chat_messages_user_created_idx
  on public.chat_messages (user_id, created_at desc);

alter table public.chat_messages enable row level security;

do $$
begin
  if not exists (select 1 from pg_policies where tablename = 'chat_messages' and policyname = 'chat_messages_select') then
    create policy "chat_messages_select" on public.chat_messages for select using (auth.uid() = user_id);
  end if;
  if not exists (select 1 from pg_policies where tablename = 'chat_messages' and policyname = 'chat_messages_insert') then
    create policy "chat_messages_insert" on public.chat_messages for insert with check (auth.uid() = user_id);
  end if;
  if not exists (select 1 from pg_policies where tablename = 'chat_messages' and policyname = 'chat_messages_delete') then
    create policy "chat_messages_delete" on public.chat_messages for delete using (auth.uid() = user_id);
  end if;
end $$;

NOTIFY pgrst, 'reload schema';

-- ===== migrations/0005_daily_meter.sql =====
-- ============================================================
-- Migration 0005: Daily Meter
-- ============================================================
-- meter_plans:    the user's task list for one month (up to 10 short task names).
-- meter_checkins: one row per task ticked on a day. A row existing = "done";
--                 un-ticking deletes the row. task_index points into meter_plans.tasks.

create table if not exists public.meter_plans (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade not null,
  month date not null,                       -- always the 1st of the month
  tasks jsonb not null default '[]'::jsonb,  -- ["Gym", "3 DSA problems", ...]
  created_at timestamptz default now() not null,
  unique (user_id, month)
);

create table if not exists public.meter_checkins (
  user_id uuid references auth.users(id) on delete cascade not null,
  day date not null,
  task_index int not null check (task_index between 0 and 9),
  created_at timestamptz default now() not null,
  primary key (user_id, day, task_index)
);

alter table public.meter_plans enable row level security;
alter table public.meter_checkins enable row level security;

do $$
declare
  t text;
begin
  foreach t in array array['meter_plans', 'meter_checkins'] loop
    if not exists (select 1 from pg_policies where tablename = t and policyname = t || '_select') then
      execute format('create policy %I on public.%I for select using (auth.uid() = user_id)', t || '_select', t);
    end if;
    if not exists (select 1 from pg_policies where tablename = t and policyname = t || '_insert') then
      execute format('create policy %I on public.%I for insert with check (auth.uid() = user_id)', t || '_insert', t);
    end if;
    if not exists (select 1 from pg_policies where tablename = t and policyname = t || '_update') then
      execute format('create policy %I on public.%I for update using (auth.uid() = user_id)', t || '_update', t);
    end if;
    if not exists (select 1 from pg_policies where tablename = t and policyname = t || '_delete') then
      execute format('create policy %I on public.%I for delete using (auth.uid() = user_id)', t || '_delete', t);
    end if;
  end loop;
end $$;

NOTIFY pgrst, 'reload schema';

-- ===== migrations/0006_plans.sql =====
-- ============================================================
-- Migration 0006: Plans and usage limits
-- ============================================================
-- profiles: which plan a user is on. No row means the Free plan.
--   plan                 'free' | 'plus' | 'pro'
--   plan_until           when a paid plan ends (null = no end date)
--   daily_chat_override  set by hand to give one user a different daily chat
--                        limit (testing, support). null = use the plan's limit.
--
-- Users can READ their own row but there is no insert/update policy on purpose:
-- only the backend (service role) may change a plan, otherwise anyone could
-- upgrade themselves for free.

create table if not exists public.profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  plan text not null default 'free' check (plan in ('free', 'plus', 'pro')),
  plan_until timestamptz,
  daily_chat_override integer check (daily_chat_override is null or daily_chat_override >= 0),
  created_at timestamptz default now() not null
);

alter table public.profiles enable row level security;

do $$
begin
  if not exists (select 1 from pg_policies where tablename = 'profiles' and policyname = 'profiles_select') then
    create policy "profiles_select" on public.profiles for select using (auth.uid() = user_id);
  end if;
end $$;

-- agent_logs.purpose: what an LLM call was for ('chat' or 'rerank').
-- Today's chats are counted as rows with purpose = 'chat' and iteration = 1.
alter table public.agent_logs add column if not exists purpose text;

create index if not exists agent_logs_user_purpose_created_idx
  on public.agent_logs (user_id, purpose, created_at desc);

NOTIFY pgrst, 'reload schema';

-- Check: the Results tab must show profiles_table = 1 and purpose_column = 1.
select
  (select count(*) from information_schema.tables
    where table_schema = 'public' and table_name = 'profiles') as profiles_table,
  (select count(*) from information_schema.columns
    where table_schema = 'public' and table_name = 'agent_logs' and column_name = 'purpose') as purpose_column;

-- ===== storage bucket (created by hand in production) =====
insert into storage.buckets (id, name, public) values ('documents', 'documents', false) on conflict (id) do nothing;

-- ===== migrations/0007_private_storage.sql =====
-- 0007: private document storage.
--
-- Before: the "documents" bucket was public, so anyone with a file URL could
-- download it without logging in.
-- After:  the bucket is private; files are served only through short-lived
-- signed URLs created by the backend after it checks the owner; storage
-- policies let a signed-in user touch only objects under "<their user id>/...".
-- The backend uses the service-role key (bypasses RLS), so the policies are
-- the second line of defence for anyone using the public anon key directly.

-- 1. Remember the path inside the bucket (not a public URL).
alter table documents add column if not exists storage_path text;

update documents
set storage_path = split_part(file_url, '/storage/v1/object/public/documents/', 2)
where storage_path is null
  and file_url like '%/storage/v1/object/public/documents/%';

-- 2. Make the bucket private, 10 MB per file, and only the file types we parse.
update storage.buckets
set public = false,
    file_size_limit = 10485760,
    allowed_mime_types = array['application/pdf', 'text/plain', 'text/markdown', 'text/csv']
where id = 'documents';

-- 3. Per-user folder policies on storage.objects (first folder = user id).
drop policy if exists "documents_owner_select" on storage.objects;
drop policy if exists "documents_owner_insert" on storage.objects;
drop policy if exists "documents_owner_update" on storage.objects;
drop policy if exists "documents_owner_delete" on storage.objects;

create policy "documents_owner_select" on storage.objects for select to authenticated
  using (bucket_id = 'documents' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "documents_owner_insert" on storage.objects for insert to authenticated
  with check (bucket_id = 'documents' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "documents_owner_update" on storage.objects for update to authenticated
  using (bucket_id = 'documents' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "documents_owner_delete" on storage.objects for delete to authenticated
  using (bucket_id = 'documents' and (storage.foldername(name))[1] = auth.uid()::text);

NOTIFY pgrst, 'reload schema';

-- Check: expect public = false, the 10 MB limit, 4 policies, and 0 rows missing a path.
select
  (select public from storage.buckets where id = 'documents') as bucket_public,
  (select file_size_limit from storage.buckets where id = 'documents') as size_limit,
  (select count(*) from pg_policies where schemaname = 'storage' and policyname like 'documents_owner_%') as policies,
  (select count(*) from documents where file_url is not null and storage_path is null) as rows_missing_path;

-- ===== migrations/0008_embedding_384_prepare.sql =====
-- 0008: step 1 of 2 for the smaller embedding model (BAAI/bge-small-en-v1.5, 384 dims).
--
-- Why: bge-base (768 dims) peaked at 542 MB RAM in the backend process, more than
-- Render's 512 MB free instance. bge-small peaked at 278 MB (measured 2026-11-30).
--
-- Plan with no search downtime:
--   0008 (this file)        add an empty embedding_384 column next to the old one
--   scripts/reembed.py      fill it for every row from the stored text
--   0009                    swap the columns, rebuild the HNSW index, update the search function
-- The app keeps using the old 768-dim column until 0009 runs.

alter table public.embeddings add column if not exists embedding_384 vector(384);

NOTIFY pgrst, 'reload schema';

-- Check: expect embedding_384_column = 1
select count(*) as embedding_384_column
from information_schema.columns
where table_schema = 'public' and table_name = 'embeddings' and column_name = 'embedding_384';

-- ===== migrations/0009_embedding_384_switch.sql =====
-- 0009: step 2 of 2. Switch search to the 384-dim column.
-- Run ONLY after scripts/reembed.py reports "0 rows left". The guard below
-- stops this file if any row is still missing its new vector.

do $$
begin
  if exists (select 1 from public.embeddings where embedding_384 is null) then
    raise exception 'Some rows have no embedding_384 yet. Run: python scripts/reembed.py';
  end if;
end $$;

-- 1. Swap columns: the 768-dim column and its index go away.
drop index if exists public.embeddings_hnsw_idx;
alter table public.embeddings drop column embedding;
alter table public.embeddings rename column embedding_384 to embedding;
alter table public.embeddings alter column embedding set not null;

-- 2. HNSW index with its parameters written out (they are pgvector's defaults,
--    chosen on purpose: at a few thousand rows per user, recall is already ~1.0).
--    m = links per node, ef_construction = candidate list size while building.
create index embeddings_hnsw_idx
  on public.embeddings using hnsw (embedding vector_cosine_ops)
  with (m = 16, ef_construction = 64);

-- 3. The old 768-dim helper is unused by the app since migration 0002.
drop function if exists public.match_embeddings(vector, float, int, uuid);
drop function if exists public.match_embeddings(vector(768), float, int, uuid);

-- 4. Hybrid search, same logic as 0002, for 384-dim vectors.
--    hnsw.ef_search = 100 (default 40): a wider candidate list at query time,
--    because the user_id filter is applied after the index scan and would
--    otherwise thin out the results. Cost is negligible at our size.
drop function if exists public.hybrid_match_embeddings(text, vector, int, uuid, text, float, float);

create or replace function public.hybrid_match_embeddings(
  query_text text,
  query_embedding vector(384),
  match_count int,
  p_user_id uuid,
  p_source_type text default null,
  full_text_weight float default 0.3,
  semantic_weight float default 0.7
)
returns table (
  id uuid,
  document_id uuid,
  content text,
  source_type text,
  file_url text,
  context text,
  similarity float
)
language sql stable
set hnsw.ef_search = 100
as $$
  with semantic_search as (
    select e.id, e.document_id, e.content, e.source_type, e.file_url, e.context,
           1 - (e.embedding <=> query_embedding) as sem_score
    from public.embeddings e
    where e.user_id = p_user_id
      and (p_source_type is null or e.source_type = p_source_type)
      and 1 - (e.embedding <=> query_embedding) > 0.2
    order by e.embedding <=> query_embedding
    limit match_count * 2
  ),
  keyword_search as (
    select e.id, e.document_id, e.content, e.source_type, e.file_url, e.context,
           ts_rank_cd(e.fts, websearch_to_tsquery('english', query_text)) as fts_score
    from public.embeddings e
    where e.user_id = p_user_id
      and (p_source_type is null or e.source_type = p_source_type)
      and e.fts @@ websearch_to_tsquery('english', query_text)
    order by fts_score desc
    limit match_count * 2
  )
  select
    coalesce(s.id, k.id), coalesce(s.document_id, k.document_id), coalesce(s.content, k.content),
    coalesce(s.source_type, k.source_type), coalesce(s.file_url, k.file_url), coalesce(s.context, k.context),
    (coalesce(s.sem_score, 0.0) * semantic_weight + coalesce(k.fts_score, 0.0) * full_text_weight) as similarity
  from semantic_search s
  full outer join keyword_search k on s.id = k.id
  order by similarity desc
  limit match_count;
$$;

NOTIFY pgrst, 'reload schema';

-- Check: expect dims = 384, hnsw_index = 1, function_args containing vector(384)
select
  (select atttypmod from pg_attribute where attrelid = 'public.embeddings'::regclass and attname = 'embedding') as dims,
  (select count(*) from pg_indexes where indexname = 'embeddings_hnsw_idx' and indexdef like '%m=''16''%') as hnsw_index,
  (select pg_get_function_arguments(oid) from pg_proc where proname = 'hybrid_match_embeddings') as function_args;
