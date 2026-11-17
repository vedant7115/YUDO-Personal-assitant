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
