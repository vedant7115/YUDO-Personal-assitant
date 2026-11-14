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
