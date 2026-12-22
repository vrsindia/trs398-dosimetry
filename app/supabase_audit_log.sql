-- Audit log table (run in Supabase SQL Editor)
create table if not exists public.audit_log (
  id text primary key,
  created_at timestamptz default now(),
  username text default '',
  role text default '',
  action text not null,
  path text default '',
  method text default '',
  detail text default '',
  ip text default '',
  entity text default '',
  entity_id text default ''
);

alter table public.audit_log add column if not exists entity text default '';
alter table public.audit_log add column if not exists entity_id text default '';

create index if not exists audit_log_created_idx on public.audit_log (created_at desc);

alter table public.audit_log enable row level security;
drop policy if exists allow_all_audit on public.audit_log;
create policy allow_all_audit on public.audit_log
  for all using (true) with check (true);

-- Users table write policy (fixes "new user not in Supabase")
alter table public.app_users enable row level security;
drop policy if exists allow_all_app_users on public.app_users;
create policy allow_all_app_users on public.app_users
  for all using (true) with check (true);
