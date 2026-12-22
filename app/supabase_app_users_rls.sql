-- Allow the app (anon or service_role key) to manage app_users
-- Run once in Supabase → SQL Editor

alter table public.app_users enable row level security;

drop policy if exists allow_all_app_users on public.app_users;
create policy allow_all_app_users on public.app_users
  for all
  using (true)
  with check (true);

-- Optional: confirm table shape
-- select column_name, data_type from information_schema.columns
-- where table_schema = 'public' and table_name = 'app_users';
