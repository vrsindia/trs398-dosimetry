-- Audit / activity log (developer only in the app)
create table if not exists public.audit_log (
  id text primary key,
  created_at timestamptz default now(),
  username text default '',
  role text default '',
  action text not null,
  path text default '',
  method text default '',
  detail text default '',
  ip text default ''
);

create index if not exists audit_log_created_idx on public.audit_log (created_at desc);

alter table public.audit_log enable row level security;

drop policy if exists allow_all_audit on public.audit_log;
create policy allow_all_audit on public.audit_log
  for all using (true) with check (true);
