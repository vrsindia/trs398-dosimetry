-- OAR constraints + multiple references (JSON)
-- Run in Supabase SQL Editor (safe to re-run)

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
  conventional_mandatory_gy double precision,
  conventional_optional_gy double precision,
  fx1_mandatory_gy double precision,
  fx1_optional_gy double precision,
  fx2_mandatory_gy double precision,
  fx2_optional_gy double precision,
  fx3_mandatory_gy double precision,
  fx3_optional_gy double precision,
  fx5_mandatory_gy double precision,
  fx5_optional_gy double precision,
  ref_title text default '',
  ref_authors text default '',
  ref_year text default '',
  ref_doi text default '',
  ref_url text default '',
  ref_citation text default '',
  references_json text default '[]',
  notes text default '',
  updated_at timestamptz default now()
);

alter table public.oar_constraints add column if not exists conventional_mandatory_gy double precision;
alter table public.oar_constraints add column if not exists conventional_optional_gy double precision;
alter table public.oar_constraints add column if not exists fx1_mandatory_gy double precision;
alter table public.oar_constraints add column if not exists fx1_optional_gy double precision;
alter table public.oar_constraints add column if not exists fx2_mandatory_gy double precision;
alter table public.oar_constraints add column if not exists fx2_optional_gy double precision;
alter table public.oar_constraints add column if not exists fx3_mandatory_gy double precision;
alter table public.oar_constraints add column if not exists fx3_optional_gy double precision;
alter table public.oar_constraints add column if not exists fx5_mandatory_gy double precision;
alter table public.oar_constraints add column if not exists fx5_optional_gy double precision;
alter table public.oar_constraints add column if not exists ref_title text default '';
alter table public.oar_constraints add column if not exists ref_authors text default '';
alter table public.oar_constraints add column if not exists ref_year text default '';
alter table public.oar_constraints add column if not exists ref_doi text default '';
alter table public.oar_constraints add column if not exists ref_url text default '';
alter table public.oar_constraints add column if not exists ref_citation text default '';
alter table public.oar_constraints add column if not exists references_json text default '[]';

create index if not exists oar_constraints_organ_idx on public.oar_constraints (organ);

alter table public.oar_constraints enable row level security;

drop policy if exists allow_all_oar on public.oar_constraints;
create policy allow_all_oar on public.oar_constraints
  for all using (true) with check (true);
