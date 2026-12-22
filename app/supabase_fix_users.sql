-- Run entire block in Supabase SQL Editor (no shortcuts / no ...)

-- 1) Ensure table exists
create table if not exists public.app_users (
  id text primary key,
  username text unique not null,
  full_name text not null default '',
  role text not null default 'observer',
  password_hash text not null default '!',
  salt text not null default '0',
  active boolean default true,
  permissions jsonb default '[]'::jsonb,
  created_by text default '',
  created_at timestamptz default now()
);

-- 2) Drop restrictive role check so doctor/technologist etc. are allowed
do $$
begin
  if exists (
    select 1 from pg_constraint
    where conname = 'app_users_role_check'
  ) then
    alter table public.app_users drop constraint app_users_role_check;
  end if;
end $$;

-- 3) RLS policy that allows the app key to write
alter table public.app_users enable row level security;
drop policy if exists allow_all_app_users on public.app_users;
create policy allow_all_app_users on public.app_users
  for all
  using (true)
  with check (true);

-- 4) Helpful index
create index if not exists app_users_username_idx on public.app_users (username);
