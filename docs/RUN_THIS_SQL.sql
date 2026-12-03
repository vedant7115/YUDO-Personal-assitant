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
