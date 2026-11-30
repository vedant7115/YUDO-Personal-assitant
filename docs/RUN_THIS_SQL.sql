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
