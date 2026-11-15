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

-- Check: the Results tab must show tables_created = 3.
select count(*) as tables_created
from information_schema.tables
where table_schema = 'public'
  and table_name in ('chat_messages', 'meter_plans', 'meter_checkins');
