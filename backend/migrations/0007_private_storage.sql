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
