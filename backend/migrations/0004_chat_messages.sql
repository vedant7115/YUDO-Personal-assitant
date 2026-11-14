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
