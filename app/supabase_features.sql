-- Optional tables for new DOSE pro features. Run in Supabase SQL editor.

create table if not exists public.audit_log (
  id text primary key,
  ts text,
  actor text,
  action text,
  entity text,
  entity_id text,
  detail text
);

alter table public.audit_log enable row level security;
drop policy if exists audit_log_all on public.audit_log;
create policy audit_log_all on public.audit_log for all using (true) with check (true);
grant all on public.audit_log to anon, authenticated, service_role;
