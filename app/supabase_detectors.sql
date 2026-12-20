-- Detectors + machine assignment (run in Supabase SQL Editor)

create table if not exists public.detectors (
  id text primary key,
  name text not null,
  detector_type text default '',
  serial_number text default '',
  calibration_factor double precision default 1.0,
  calibration_quality text default 'Co-60',
  calibration_date text default '',
  calibration_lab text default '',
  next_due_date text default '',
  notes text default '',
  unit text default 'Gy/nC',
  updated_at timestamptz default now()
);

-- Many-to-many: which detectors are assigned to which machines
create table if not exists public.machine_detectors (
  machine_id text not null,
  detector_id text not null,
  is_primary boolean default false,
  notes text default '',
  primary key (machine_id, detector_id)
);

create index if not exists machine_detectors_detector_idx
  on public.machine_detectors (detector_id);

alter table public.detectors enable row level security;
alter table public.machine_detectors enable row level security;

do $$
begin
  if not exists (
    select 1 from pg_policies where tablename = 'detectors' and policyname = 'allow_all_det'
  ) then
    create policy allow_all_det on public.detectors for all using (true) with check (true);
  end if;
  if not exists (
    select 1 from pg_policies where tablename = 'machine_detectors' and policyname = 'allow_all_md'
  ) then
    create policy allow_all_md on public.machine_detectors for all using (true) with check (true);
  end if;
end $$;
