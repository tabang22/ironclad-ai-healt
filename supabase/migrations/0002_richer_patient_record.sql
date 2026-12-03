-- =====================================================================
-- Ironclad Health - 0002 richer patient record (Roadmap Stage 1c)
--
-- Adds, without changing anything 0001 created:
--   1. visits: breathing rate, alertness (ACVPU), extra oxygen, and a
--      snapshot of allergies and risk factors at the time of the visit.
--   2. visit_symptoms and visit_exam_findings: one row per symptom /
--      finding of a visit, including ones asked about and ABSENT.
--      Like visits, they can never be changed or deleted (D7).
--   3. patient_conditions, patient_medicines, patient_allergies: the
--      patient's history. Nothing is deleted: a stopped medicine gets an
--      end date; a mistake is marked "entered in error". So the history
--      over time is always visible.
--   4. record_visit() and save_patient_history(): save everything in one
--      go (all or nothing). They run AS THE USER, so every security rule
--      still applies (D5).
--
-- Column names match the engine (engine/src/ironclad_engine/models/patient.py).
-- Symptom codes match knowledge/findings/symptoms.yaml.
-- Tested on a practice database: supabase/tests/ (see README there).
-- =====================================================================


-- ---------------------------------------------------------------------
-- 1. New columns on existing tables
-- ---------------------------------------------------------------------
alter table public.visits
  add column respiratory_rate    numeric(4,1) check (respiratory_rate between 0 and 200),
  add column consciousness       text check (consciousness in
                                   ('alert', 'new confusion', 'voice', 'pain', 'unresponsive')),
  add column on_oxygen           boolean,
  -- Snapshots at this visit (the patient's history may change later)
  add column allergies           text[] not null default '{}',
  add column no_known_allergies  boolean not null default false,
  add column risk_factors        text[] not null default '{}';

alter table public.patients
  -- True only if the patient was asked and has no allergies.
  add column no_known_allergies  boolean not null default false,
  add column risk_factors        text[] not null default '{}';


-- ---------------------------------------------------------------------
-- 2. Symptoms and examination findings of a visit (permanent records)
-- ---------------------------------------------------------------------
create table public.visit_symptoms (
  id             uuid primary key default gen_random_uuid(),
  visit_id       uuid not null references public.visits (id) on delete restrict,
  -- Copied from the visit by a trigger; never sent by the app.
  patient_id     uuid not null references public.patients (id) on delete restrict,
  clinic_id      uuid references public.clinics (id) on delete restrict,
  created_by     uuid references auth.users (id) on delete restrict,
  created_at     timestamptz not null default now(),

  code           text check (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$' and length(code) <= 80),
  name           text not null check (length(btrim(name)) between 1 and 200),
  present        boolean not null default true,  -- false = asked, and absent
  site           text check (length(site) <= 100),
  duration_days  numeric(7,2) check (duration_days between 0 and 36500),
  severity       text check (severity in ('mild', 'moderate', 'severe')),
  onset          text check (length(onset) <= 50),
  notes          text check (length(notes) <= 500),
  entered_as     text check (length(entered_as) <= 200)  -- words originally typed
);

create table public.visit_exam_findings (
  id          uuid primary key default gen_random_uuid(),
  visit_id    uuid not null references public.visits (id) on delete restrict,
  patient_id  uuid not null references public.patients (id) on delete restrict,
  clinic_id   uuid references public.clinics (id) on delete restrict,
  created_by  uuid references auth.users (id) on delete restrict,
  created_at  timestamptz not null default now(),

  code        text check (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$' and length(code) <= 80),
  name        text not null check (length(btrim(name)) between 1 and 200),
  present     boolean not null default true,
  site        text check (length(site) <= 100),
  detail      text check (length(detail) <= 500)
);


-- ---------------------------------------------------------------------
-- 3. Patient history: conditions, medicines, allergies
--    ended_at NULL = current. Rows are never deleted.
-- ---------------------------------------------------------------------
create table public.patient_conditions (
  id                uuid primary key default gen_random_uuid(),
  patient_id        uuid not null references public.patients (id) on delete restrict,
  clinic_id         uuid references public.clinics (id) on delete restrict,
  name              text not null check (length(btrim(name)) between 1 and 200),
  status            text not null default 'active' check (status in ('active', 'past', 'unknown')),
  since_year        integer check (since_year between 1900 and 2100),
  notes             text check (length(notes) <= 500),
  recorded_at       timestamptz not null default now(),
  ended_at          timestamptz,
  entered_in_error  boolean not null default false,
  created_by        uuid references auth.users (id) on delete restrict,
  updated_by        uuid references auth.users (id) on delete restrict,
  updated_at        timestamptz not null default now()
);

create table public.patient_medicines (
  id                uuid primary key default gen_random_uuid(),
  patient_id        uuid not null references public.patients (id) on delete restrict,
  clinic_id         uuid references public.clinics (id) on delete restrict,
  name              text not null check (length(btrim(name)) between 1 and 200),
  dose              text check (length(dose) <= 100),
  frequency         text check (length(frequency) <= 100),
  notes             text check (length(notes) <= 500),
  recorded_at       timestamptz not null default now(),
  ended_at          timestamptz,
  entered_in_error  boolean not null default false,
  created_by        uuid references auth.users (id) on delete restrict,
  updated_by        uuid references auth.users (id) on delete restrict,
  updated_at        timestamptz not null default now()
);

create table public.patient_allergies (
  id                uuid primary key default gen_random_uuid(),
  patient_id        uuid not null references public.patients (id) on delete restrict,
  clinic_id         uuid references public.clinics (id) on delete restrict,
  substance         text not null check (length(btrim(substance)) between 1 and 200),
  reaction          text check (length(reaction) <= 200),
  severity          text not null default 'unknown'
                      check (severity in ('mild', 'moderate', 'severe', 'unknown')),
  recorded_at       timestamptz not null default now(),
  ended_at          timestamptz,
  entered_in_error  boolean not null default false,
  created_by        uuid references auth.users (id) on delete restrict,
  updated_by        uuid references auth.users (id) on delete restrict,
  updated_at        timestamptz not null default now()
);


-- ---------------------------------------------------------------------
-- 4. Indexes
-- ---------------------------------------------------------------------
create index visit_symptoms_visit_idx        on public.visit_symptoms (visit_id);
-- "Which patients had fever and cough?" - used by infection matching later.
create index visit_symptoms_patient_code_idx on public.visit_symptoms (patient_id, code);
create index visit_exam_findings_visit_idx   on public.visit_exam_findings (visit_id);
create index patient_conditions_patient_idx  on public.patient_conditions (patient_id) where ended_at is null;
create index patient_medicines_patient_idx   on public.patient_medicines (patient_id) where ended_at is null;
create index patient_allergies_patient_idx   on public.patient_allergies (patient_id) where ended_at is null;


-- ---------------------------------------------------------------------
-- 5. Helper and triggers
-- ---------------------------------------------------------------------

-- May the logged-in user add details to this visit? Only the person who
-- recorded it, and only within an hour, so an old visit's meaning cannot
-- be changed later by adding symptoms to it.
create function private.can_add_to_visit(target_visit uuid)
returns boolean language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from public.visits v
    where v.id = target_visit
      and v.recorded_by = (select auth.uid())
      and v.recorded_at > now() - interval '1 hour'
  )
$$;

-- 5a. Symptoms / findings: copy patient and clinic from the visit.
--     Runs as the user, so the visit must be visible to them.
create function private.visit_detail_before_insert()
returns trigger language plpgsql set search_path = ''
as $$
declare
  uid uuid := (select auth.uid());
  v   record;
begin
  select vi.patient_id, vi.clinic_id into v
  from public.visits vi where vi.id = new.visit_id;
  if not found then
    raise exception 'Visit not found or not accessible.';
  end if;
  new.patient_id := v.patient_id;
  new.clinic_id := v.clinic_id;
  new.name := btrim(new.name);
  if uid is not null then
    new.created_by := uid;
    new.created_at := now();
  end if;
  return new;
end $$;

create trigger visit_symptoms_before_insert
  before insert on public.visit_symptoms
  for each row execute function private.visit_detail_before_insert();
create trigger visit_exam_findings_before_insert
  before insert on public.visit_exam_findings
  for each row execute function private.visit_detail_before_insert();

-- Permanent, like visits (D7).
create trigger visit_symptoms_immutable
  before update or delete on public.visit_symptoms
  for each row execute function private.block_changes();
create trigger visit_symptoms_no_truncate
  before truncate on public.visit_symptoms
  for each statement execute function private.block_changes();
create trigger visit_exam_findings_immutable
  before update or delete on public.visit_exam_findings
  for each row execute function private.block_changes();
create trigger visit_exam_findings_no_truncate
  before truncate on public.visit_exam_findings
  for each statement execute function private.block_changes();

-- 5b. History rows. On insert: copy clinic from the patient, fill audit
--     fields. On update: ONLY "ended" (once) and "entered in error"
--     (once) may change. To change a dose, end the old row and add a
--     new one, so the history shows what changed and when.
create function private.history_before_write()
returns trigger language plpgsql set search_path = ''
as $$
declare
  uid  uuid := (select auth.uid());
  pt   record;
  free text[] := array['ended_at', 'entered_in_error', 'updated_at', 'updated_by'];
begin
  if tg_op = 'INSERT' then
    select p.clinic_id into pt from public.patients p where p.id = new.patient_id;
    if not found then
      raise exception 'Patient not found or not accessible.';
    end if;
    new.clinic_id := pt.clinic_id;
    new.recorded_at := now();
    new.ended_at := null;
    new.entered_in_error := false;
    new.created_by := uid;
  else
    if (to_jsonb(new) - free) is distinct from (to_jsonb(old) - free) then
      raise exception 'History entries cannot be edited. End this one and add a new one.';
    end if;
    if old.ended_at is not null and new.ended_at is distinct from old.ended_at then
      raise exception 'An ended history entry cannot be reopened. Add a new one.';
    end if;
    if old.entered_in_error and not new.entered_in_error then
      raise exception 'An entry marked as an error cannot be unmarked.';
    end if;
  end if;
  new.updated_at := now();
  new.updated_by := uid;
  return new;
end $$;

create trigger patient_conditions_before_write
  before insert or update on public.patient_conditions
  for each row execute function private.history_before_write();
create trigger patient_medicines_before_write
  before insert or update on public.patient_medicines
  for each row execute function private.history_before_write();
create trigger patient_allergies_before_write
  before insert or update on public.patient_allergies
  for each row execute function private.history_before_write();

-- Never deleted.
create function private.block_deletes()
returns trigger language plpgsql set search_path = ''
as $$
begin
  raise exception '% entries cannot be deleted. Mark them ended or entered in error.',
    tg_table_name;
end $$;

create trigger patient_conditions_no_delete
  before delete on public.patient_conditions
  for each row execute function private.block_deletes();
create trigger patient_medicines_no_delete
  before delete on public.patient_medicines
  for each row execute function private.block_deletes();
create trigger patient_allergies_no_delete
  before delete on public.patient_allergies
  for each row execute function private.block_deletes();
create trigger patient_conditions_no_truncate
  before truncate on public.patient_conditions
  for each statement execute function private.block_deletes();
create trigger patient_medicines_no_truncate
  before truncate on public.patient_medicines
  for each statement execute function private.block_deletes();
create trigger patient_allergies_no_truncate
  before truncate on public.patient_allergies
  for each statement execute function private.block_deletes();

revoke all on function private.can_add_to_visit(uuid),
  private.visit_detail_before_insert(), private.history_before_write(),
  private.block_deletes()
  from public, anon, authenticated;
grant execute on function private.can_add_to_visit(uuid) to authenticated;


-- ---------------------------------------------------------------------
-- 6. Table permissions (same approach as 0001: remove all, grant only
--    what is needed; no DELETE anywhere; nothing when not logged in)
-- ---------------------------------------------------------------------
revoke all on public.visit_symptoms, public.visit_exam_findings,
              public.patient_conditions, public.patient_medicines,
              public.patient_allergies
  from anon, authenticated;

grant insert (respiratory_rate, consciousness, on_oxygen,
              allergies, no_known_allergies, risk_factors)
  on public.visits to authenticated;
grant insert (no_known_allergies, risk_factors) on public.patients to authenticated;
grant update (no_known_allergies, risk_factors) on public.patients to authenticated;

grant select on public.visit_symptoms to authenticated;
grant insert (visit_id, code, name, present, site, duration_days, severity,
              onset, notes, entered_as)
  on public.visit_symptoms to authenticated;

grant select on public.visit_exam_findings to authenticated;
grant insert (visit_id, code, name, present, site, detail)
  on public.visit_exam_findings to authenticated;

grant select on public.patient_conditions, public.patient_medicines,
                public.patient_allergies to authenticated;
grant insert (patient_id, name, status, since_year, notes)
  on public.patient_conditions to authenticated;
grant insert (patient_id, name, dose, frequency, notes)
  on public.patient_medicines to authenticated;
grant insert (patient_id, substance, reaction, severity)
  on public.patient_allergies to authenticated;
grant update (ended_at, entered_in_error)
  on public.patient_conditions, public.patient_medicines,
     public.patient_allergies to authenticated;


-- ---------------------------------------------------------------------
-- 7. Row Level Security
-- ---------------------------------------------------------------------
alter table public.visit_symptoms      enable row level security;
alter table public.visit_exam_findings enable row level security;
alter table public.patient_conditions  enable row level security;
alter table public.patient_medicines   enable row level security;
alter table public.patient_allergies   enable row level security;

-- Symptoms: staff of the clinic, or the patient themselves.
create policy visit_symptoms_select on public.visit_symptoms
  for select to authenticated
  using ((select private.is_staff_of(clinic_id)) or (select private.is_own_patient(patient_id)));

create policy visit_symptoms_insert on public.visit_symptoms
  for insert to authenticated
  with check (
    (select private.can_add_to_visit(visit_id))
    and ((select private.is_staff_of(clinic_id)) or (select private.is_own_patient(patient_id)))
  );

-- Examination findings: everyone who may see the visit may see them,
-- but only staff (who examine patients) may add them.
create policy visit_exam_findings_select on public.visit_exam_findings
  for select to authenticated
  using ((select private.is_staff_of(clinic_id)) or (select private.is_own_patient(patient_id)));

create policy visit_exam_findings_insert on public.visit_exam_findings
  for insert to authenticated
  with check (
    (select private.can_add_to_visit(visit_id)) and (select private.is_staff_of(clinic_id))
  );

-- History: staff of the clinic, or the patient. A patient may change
-- only their own self-registered record (same rule as 0001 patients).
create policy patient_conditions_select on public.patient_conditions
  for select to authenticated
  using ((select private.is_staff_of(clinic_id)) or (select private.is_own_patient(patient_id)));
create policy patient_conditions_insert on public.patient_conditions
  for insert to authenticated
  with check ((select private.is_staff_of(clinic_id))
              or (clinic_id is null and (select private.is_own_patient(patient_id))));
create policy patient_conditions_update on public.patient_conditions
  for update to authenticated
  using ((select private.is_staff_of(clinic_id))
         or (clinic_id is null and (select private.is_own_patient(patient_id))))
  with check ((select private.is_staff_of(clinic_id))
              or (clinic_id is null and (select private.is_own_patient(patient_id))));

create policy patient_medicines_select on public.patient_medicines
  for select to authenticated
  using ((select private.is_staff_of(clinic_id)) or (select private.is_own_patient(patient_id)));
create policy patient_medicines_insert on public.patient_medicines
  for insert to authenticated
  with check ((select private.is_staff_of(clinic_id))
              or (clinic_id is null and (select private.is_own_patient(patient_id))));
create policy patient_medicines_update on public.patient_medicines
  for update to authenticated
  using ((select private.is_staff_of(clinic_id))
         or (clinic_id is null and (select private.is_own_patient(patient_id))))
  with check ((select private.is_staff_of(clinic_id))
              or (clinic_id is null and (select private.is_own_patient(patient_id))));

create policy patient_allergies_select on public.patient_allergies
  for select to authenticated
  using ((select private.is_staff_of(clinic_id)) or (select private.is_own_patient(patient_id)));
create policy patient_allergies_insert on public.patient_allergies
  for insert to authenticated
  with check ((select private.is_staff_of(clinic_id))
              or (clinic_id is null and (select private.is_own_patient(patient_id))));
create policy patient_allergies_update on public.patient_allergies
  for update to authenticated
  using ((select private.is_staff_of(clinic_id))
         or (clinic_id is null and (select private.is_own_patient(patient_id))))
  with check ((select private.is_staff_of(clinic_id))
              or (clinic_id is null and (select private.is_own_patient(patient_id))));

-- No DELETE policies anywhere: forbidden.


-- ---------------------------------------------------------------------
-- 8. Save-it-all-at-once functions.
--    SECURITY INVOKER: they run as the logged-in user, so every rule
--    above still applies. If any part fails, nothing is saved.
-- ---------------------------------------------------------------------

-- 8a. One visit with its symptoms and examination findings.
--     Returns the new visit's id.
create function public.record_visit(
  visit jsonb,
  symptoms jsonb default '[]'::jsonb,
  exam_findings jsonb default '[]'::jsonb
)
returns uuid language plpgsql security invoker set search_path = ''
as $$
declare
  vid uuid;
begin
  if jsonb_typeof(visit) is distinct from 'object' then
    raise exception 'visit must be an object';
  end if;
  if jsonb_typeof(symptoms) is distinct from 'array'
     or jsonb_typeof(exam_findings) is distinct from 'array' then
    raise exception 'symptoms and exam_findings must be lists';
  end if;
  if jsonb_array_length(symptoms) > 100 or jsonb_array_length(exam_findings) > 100 then
    raise exception 'Too many symptoms or findings (100 at most).';
  end if;

  insert into public.visits (
    patient_id, pregnant, pregnancy_weeks,
    bp_systolic, bp_diastolic, pulse, temperature_c,
    blood_sugar_mmol, blood_sugar_hi, oxygen_pct, weight_kg,
    respiratory_rate, consciousness, on_oxygen,
    symptoms, duration, conditions, medicines,
    allergies, no_known_allergies, risk_factors)
  select
    r.patient_id, r.pregnant, r.pregnancy_weeks,
    r.bp_systolic, r.bp_diastolic, r.pulse, r.temperature_c,
    r.blood_sugar_mmol, coalesce(r.blood_sugar_hi, false), r.oxygen_pct, r.weight_kg,
    r.respiratory_rate, r.consciousness, r.on_oxygen,
    coalesce(r.symptoms, ''), coalesce(r.duration, ''),
    coalesce(r.conditions, '{}'), coalesce(r.medicines, '{}'),
    coalesce(r.allergies, '{}'), coalesce(r.no_known_allergies, false),
    coalesce(r.risk_factors, '{}')
  from jsonb_populate_record(null::public.visits, visit) r
  returning id into vid;

  insert into public.visit_symptoms
    (visit_id, code, name, present, site, duration_days, severity, onset, notes, entered_as)
  select vid, s.code, s.name, coalesce(s.present, true), s.site, s.duration_days,
         s.severity, s.onset, s.notes, s.entered_as
  from jsonb_populate_recordset(null::public.visit_symptoms, symptoms) s;

  insert into public.visit_exam_findings (visit_id, code, name, present, site, detail)
  select vid, f.code, f.name, coalesce(f.present, true), f.site, f.detail
  from jsonb_populate_recordset(null::public.visit_exam_findings, exam_findings) f;

  return vid;
end $$;

-- 8b. Replace the patient's CURRENT conditions, medicines and allergies
--     with the lists given. Entries no longer in the list are ended
--     (not deleted); new ones are added; unchanged ones are left alone.
--     Also keeps the short name lists on public.patients up to date.
create function public.save_patient_history(
  patient uuid,
  conditions jsonb default '[]'::jsonb,
  medicines jsonb default '[]'::jsonb,
  allergies jsonb default '[]'::jsonb,
  no_known_allergies boolean default false
)
returns void language plpgsql security invoker set search_path = ''
as $$
begin
  if jsonb_typeof(conditions) is distinct from 'array'
     or jsonb_typeof(medicines) is distinct from 'array'
     or jsonb_typeof(allergies) is distinct from 'array' then
    raise exception 'conditions, medicines and allergies must be lists';
  end if;
  if no_known_allergies and jsonb_array_length(allergies) > 0 then
    raise exception 'Allergies are listed but "no known allergies" is also ticked.';
  end if;
  if not exists (select 1 from public.patients p where p.id = patient) then
    raise exception 'Patient not found or not accessible.';
  end if;

  -- Conditions
  update public.patient_conditions c set ended_at = now()
  where c.patient_id = patient and c.ended_at is null and not c.entered_in_error
    and not exists (
      select 1 from jsonb_populate_recordset(null::public.patient_conditions, conditions) n
      where lower(btrim(n.name)) = lower(c.name)
        and coalesce(n.status, 'active') = c.status
        and n.since_year is not distinct from c.since_year
        and n.notes is not distinct from c.notes);
  insert into public.patient_conditions (patient_id, name, status, since_year, notes)
  select distinct on (lower(btrim(n.name)))
         patient, btrim(n.name), coalesce(n.status, 'active'), n.since_year, n.notes
  from jsonb_populate_recordset(null::public.patient_conditions, conditions) n
  where not exists (
    select 1 from public.patient_conditions c
    where c.patient_id = patient and c.ended_at is null and not c.entered_in_error
      and lower(c.name) = lower(btrim(n.name)));

  -- Medicines
  update public.patient_medicines m set ended_at = now()
  where m.patient_id = patient and m.ended_at is null and not m.entered_in_error
    and not exists (
      select 1 from jsonb_populate_recordset(null::public.patient_medicines, medicines) n
      where lower(btrim(n.name)) = lower(m.name)
        and n.dose is not distinct from m.dose
        and n.frequency is not distinct from m.frequency
        and n.notes is not distinct from m.notes);
  insert into public.patient_medicines (patient_id, name, dose, frequency, notes)
  select distinct on (lower(btrim(n.name)))
         patient, btrim(n.name), n.dose, n.frequency, n.notes
  from jsonb_populate_recordset(null::public.patient_medicines, medicines) n
  where not exists (
    select 1 from public.patient_medicines m
    where m.patient_id = patient and m.ended_at is null and not m.entered_in_error
      and lower(m.name) = lower(btrim(n.name)));

  -- Allergies
  update public.patient_allergies a set ended_at = now()
  where a.patient_id = patient and a.ended_at is null and not a.entered_in_error
    and not exists (
      select 1 from jsonb_populate_recordset(null::public.patient_allergies, allergies) n
      where lower(btrim(n.substance)) = lower(a.substance)
        and n.reaction is not distinct from a.reaction
        and coalesce(n.severity, 'unknown') = a.severity);
  insert into public.patient_allergies (patient_id, substance, reaction, severity)
  select distinct on (lower(btrim(n.substance)))
         patient, btrim(n.substance), n.reaction, coalesce(n.severity, 'unknown')
  from jsonb_populate_recordset(null::public.patient_allergies, allergies) n
  where not exists (
    select 1 from public.patient_allergies a
    where a.patient_id = patient and a.ended_at is null and not a.entered_in_error
      and lower(a.substance) = lower(btrim(n.substance)));

  -- Short summary on the patient record (used by 0001-era screens).
  update public.patients p set
    conditions = array(select c.name from public.patient_conditions c
                       where c.patient_id = patient and c.ended_at is null
                         and not c.entered_in_error order by c.recorded_at, c.name),
    medicines = array(select m.name from public.patient_medicines m
                      where m.patient_id = patient and m.ended_at is null
                        and not m.entered_in_error order by m.recorded_at, m.name),
    no_known_allergies = save_patient_history.no_known_allergies
  where p.id = patient;
end $$;

revoke all on function public.record_visit(jsonb, jsonb, jsonb),
  public.save_patient_history(uuid, jsonb, jsonb, jsonb, boolean)
  from public, anon;
grant execute on function public.record_visit(jsonb, jsonb, jsonb),
  public.save_patient_history(uuid, jsonb, jsonb, jsonb, boolean)
  to authenticated;
