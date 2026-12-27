-- Session table so login survives multi-worker / restarts
create table if not exists public.app_sessions (
  token text primary key,
  user_id text not null,
  created_at timestamptz default now()
);

alter table public.app_sessions enable row level security;
drop policy if exists allow_all_sessions on public.app_sessions;
create policy allow_all_sessions on public.app_sessions
  for all using (true) with check (true);
