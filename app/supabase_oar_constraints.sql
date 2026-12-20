-- OAR constraints (planning limits by fractionation)
-- Run once in Supabase SQL Editor

create table if not exists public.oar_constraints (
  id text primary key,
  organ text not null,
  endpoint text default '',
  metric text default 'Dmax',
  conventional_gy double precision,
  fx1_gy double precision,
  fx2_gy double precision,
  fx3_gy double precision,
  fx5_gy double precision,
  notes text default '',
  updated_at timestamptz default now()
);

create index if not exists oar_constraints_organ_idx on public.oar_constraints (organ);

alter table public.oar_constraints enable row level security;

do $$
begin
  if not exists (
    select 1 from pg_policies
    where tablename = 'oar_constraints' and policyname = 'allow_all_oar'
  ) then
    create policy allow_all_oar on public.oar_constraints
      for all using (true) with check (true);
  end if;
end $$;

-- No seed data: constraints are entered by developer/admin in the app only.
