-- =====================================================================
-- Ironclad Health - 0001 initial schema
--
-- Tables: clinics, profiles, patients, visits, assessments.
-- Security: Row Level Security (RLS) on every table, clinic isolation,
-- no edits or deletes of visits/assessments, no SA ID numbers.
--
-- Decisions used: D5 (engine writes as the user), D6 (no names / SA ID),
-- D7 (visits and assessments cannot be changed), D4 (patients never see
-- clinician-only results), Stage 1 approvals (full date of birth, three
-- roles, job title stored separately, engine verification prepared).
--
-- NOT YET SECURE: engine verification. Every assessment is stored as
-- 'unverified'. See section 7.
-- =====================================================================


-- ---------------------------------------------------------------------
-- 0. Private schema for helper functions.
--    Supabase's API only exposes the "public" schema, so nothing in
--    "private" can be called directly from the app.
-- ---------------------------------------------------------------------
create schema if not exists private;
revoke all on schema private from public;
grant usage on schema private to authenticated;


-- ---------------------------------------------------------------------
-- 1. Tables
-- ---------------------------------------------------------------------

-- One clinic. Created by the founder in the Supabase dashboard only.
create table public.clinics (
  id          uuid primary key default gen_random_uuid(),
  name        text not null check (length(btrim(name)) between 1 and 200),
  created_at  timestamptz not null default now()
);

-- One person who can log in. Created automatically at sign-up as a
-- 'patient'. Only a clinic_admin (or the founder) can change roles.
create table public.profiles (
  id            uuid primary key references auth.users (id) on delete cascade,
  role          text not null default 'patient'
                  check (role in ('patient', 'clinician', 'clinic_admin')),
  clinic_id     uuid references public.clinics (id) on delete restrict,
  job_title     text check (job_title in ('nurse', 'doctor', 'other')),
  display_name  text check (length(display_name) <= 100),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  -- Staff always belong to a clinic. Patient accounts never do: a
  -- patient is connected to clinics through public.patients.user_id.
  constraint staff_need_clinic check (
    (role = 'patient' and clinic_id is null and job_title is null)
    or (role in ('clinician', 'clinic_admin') and clinic_id is not null)
  )
);

-- One registered patient. No name, no SA ID number (D6).
create table public.patients (
  id             uuid primary key default gen_random_uuid(),
  -- NULL clinic = a patient who registered themselves in the app (V1).
  clinic_id      uuid references public.clinics (id) on delete restrict,
  file_number    text,
  -- V1: patients enter their own name (D10 replaces D6 for self-registered
  -- patients). Clinic-registered patients still need no name.
  full_name      text,
  date_of_birth  date not null,
  sex            text check (sex in ('F', 'M')),
  conditions     text[] not null default '{}',
  medicines      text[] not null default '{}',
  -- The patient's own login. Set automatically when a patient registers
  -- themselves. Linking a clinic record to a login is a later step.
  user_id        uuid unique references auth.users (id) on delete set null,
  created_by     uuid references auth.users (id) on delete restrict,
  created_at     timestamptz not null default now(),
  updated_by     uuid references auth.users (id) on delete restrict,
  updated_at     timestamptz not null default now(),

  constraint file_number_length check (
    file_number = btrim(file_number) and length(file_number) between 1 and 40
  ),
  constraint clinic_patient_needs_file_number check (
    clinic_id is null or file_number is not null
  ),
  constraint self_patient_needs_owner check (
    clinic_id is not null or user_id is not null
  ),
  constraint full_name_valid check (
    length(btrim(full_name)) between 1 and 200
    and regexp_replace(full_name, '[[:space:].-]', '', 'g') !~ '[0-9]{13}'
  ),
  -- Block SA ID numbers (13 digits). Spaces, dots and dashes are removed
  -- first, so "800101 5009 087" is also caught. Any run of 13+ digits is
  -- refused, which can also block a genuine 13-digit file number.
  constraint file_number_not_sa_id check (
    regexp_replace(file_number, '[[:space:].-]', '', 'g') !~ '[0-9]{13}'
  ),
  constraint file_number_unique_per_clinic unique (clinic_id, file_number)
);

-- One check: readings and symptoms recorded at one time.
-- Column names match the engine (engine/clinic_assistant/patient.py).
-- Values are stored as entered: the ENGINE decides what is implausible
-- and reports it. The limits here only stop obvious junk.
create table public.visits (
  id                uuid primary key default gen_random_uuid(),
  patient_id        uuid not null references public.patients (id) on delete restrict,
  clinic_id         uuid references public.clinics (id) on delete restrict,
  source            text not null check (source in ('clinician', 'patient')),
  recorded_by       uuid references auth.users (id) on delete restrict,
  recorded_at       timestamptz not null default now(),
  -- Worked out from date_of_birth when the visit is saved (trigger).
  age_years         numeric(5,2) check (age_years between 0 and 130),

  pregnant          boolean,
  pregnancy_weeks   numeric(4,1) check (pregnancy_weeks between 0 and 60),

  bp_systolic       numeric(5,1) check (bp_systolic between 0 and 1000),
  bp_diastolic      numeric(5,1) check (bp_diastolic between 0 and 1000),
  pulse             numeric(5,1) check (pulse between 0 and 1000),
  temperature_c     numeric(4,1) check (temperature_c between 0 and 100),
  blood_sugar_mmol  numeric(5,1) check (blood_sugar_mmol between 0 and 1000),
  blood_sugar_hi    boolean not null default false,   -- meter showed "HI"
  oxygen_pct        numeric(4,1) check (oxygen_pct between 0 and 200),
  weight_kg         numeric(5,1) check (weight_kg between 0 and 1000),

  symptoms          text not null default '' check (length(symptoms) <= 2000),
  duration          text not null default '' check (length(duration) <= 200),
  -- Snapshot of history at this visit (patients.* may change later).
  conditions        text[] not null default '{}',
  medicines         text[] not null default '{}'
);

-- What the engine concluded for a visit. One visit can have several
-- (for example a clinician version and a patient version).
create table public.assessments (
  id                   uuid primary key default gen_random_uuid(),
  visit_id             uuid not null references public.visits (id) on delete restrict,
  patient_id           uuid not null references public.patients (id) on delete restrict,
  clinic_id            uuid references public.clinics (id) on delete restrict,
  audience             text not null check (audience in ('clinician', 'patient')),
  created_by           uuid references auth.users (id) on delete restrict,
  created_at           timestamptz not null default now(),

  -- Safety check (fixed rules), same fields as Assessment.to_dict()
  level                text not null check (level in ('URGENT', 'PRIORITY', 'NONE')),
  banner               text,
  reasons              text[] not null default '{}',
  reading_problems     text[] not null default '{}',
  notes                text[] not null default '{}',
  missing              text[] not null default '{}',
  signs_found          text[] not null default '{}',
  rules_version        text not null check (length(rules_version) between 1 and 40),

  -- AI part
  ai_requested         boolean not null default false,
  ai_text              text check (length(ai_text) <= 50000),
  ai_error             text check (length(ai_error) <= 1000),
  ai_model             text check (length(ai_model) <= 100),

  -- Engine verification - PREPARED ONLY, NOT ACTIVE (see section 7).
  engine_key_id        text check (length(engine_key_id) <= 100),
  engine_signature     text check (length(engine_signature) <= 1000),
  verification_status  text not null default 'unverified'
                         check (verification_status in ('unverified', 'engine_verified'))
);


-- ---------------------------------------------------------------------
-- 2. Indexes (clinic lists, dashboards and trend analysis over time)
-- ---------------------------------------------------------------------
create index profiles_clinic_idx        on public.profiles (clinic_id);
create index patients_clinic_idx        on public.patients (clinic_id);
create index visits_patient_time_idx    on public.visits (patient_id, recorded_at desc);  -- trends
create index visits_clinic_time_idx     on public.visits (clinic_id, recorded_at desc);
create index assessments_visit_idx      on public.assessments (visit_id);
create index assessments_patient_idx    on public.assessments (patient_id, created_at desc);
create index assessments_clinic_lvl_idx on public.assessments (clinic_id, level, created_at desc); -- dashboard


-- ---------------------------------------------------------------------
-- 3. Helper functions used by the security rules.
--    SECURITY DEFINER lets them read profiles without the rules looping
--    on themselves. Each one only answers about the logged-in user.
-- ---------------------------------------------------------------------
create function private.my_clinic_id()
returns uuid language sql stable security definer set search_path = ''
as $$
  select p.clinic_id from public.profiles p
  where p.id = (select auth.uid()) and p.role in ('clinician', 'clinic_admin')
$$;

create function private.is_staff_of(target_clinic uuid)
returns boolean language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from public.profiles p
    where p.id = (select auth.uid())
      and p.role in ('clinician', 'clinic_admin')
      and p.clinic_id = target_clinic
  )
$$;

create function private.is_admin_of(target_clinic uuid)
returns boolean language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from public.profiles p
    where p.id = (select auth.uid())
      and p.role = 'clinic_admin'
      and p.clinic_id = target_clinic
  )
$$;

create function private.is_own_patient(target_patient uuid)
returns boolean language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from public.patients pt
    where pt.id = target_patient and pt.user_id = (select auth.uid())
  )
$$;


-- ---------------------------------------------------------------------
-- 4. Triggers: fill in trusted values, block forbidden changes
--    auth.uid() is NULL in the dashboard / SQL editor (trusted founder
--    access). From the app or engine it is the logged-in user.
-- ---------------------------------------------------------------------

-- 4a. New sign-up -> profile with role 'patient'.
--     The role is NEVER taken from sign-up data (the user controls it).
create function private.handle_new_user()
returns trigger language plpgsql security definer set search_path = ''
as $$
begin
  insert into public.profiles (id, display_name)
  values (new.id,
          left(nullif(btrim(new.raw_user_meta_data ->> 'display_name'), ''), 100));
  return new;
end $$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function private.handle_new_user();

-- 4b. Profile changes. A user may change only their display name.
--     Role, clinic and job title: only a clinic_admin, only for other
--     staff in their own clinic, and only within that clinic.
create function private.profiles_guard()
returns trigger language plpgsql security definer set search_path = ''
as $$
declare
  uid uuid := (select auth.uid());
begin
  new.updated_at := now();
  if uid is null then
    return new;  -- founder in dashboard / SQL editor
  end if;
  if new.id is distinct from old.id or new.created_at is distinct from old.created_at then
    raise exception 'Profile id and creation time cannot be changed.';
  end if;
  if new.role is distinct from old.role
     or new.clinic_id is distinct from old.clinic_id
     or new.job_title is distinct from old.job_title then
    if old.id = uid then
      raise exception 'You cannot change your own role, clinic or job title.';
    end if;
    if not private.is_admin_of(old.clinic_id) then
      raise exception 'Only a clinic admin of this clinic can change roles.';
    end if;
    if new.clinic_id is not null and new.clinic_id <> old.clinic_id then
      raise exception 'Staff cannot be moved to another clinic from the app.';
    end if;
  end if;
  return new;
end $$;

create trigger profiles_guard
  before update on public.profiles
  for each row execute function private.profiles_guard();

-- 4c. Patients: fill clinic and audit fields, check date of birth.
create function private.patients_before_write()
returns trigger language plpgsql set search_path = ''
as $$
declare
  uid uuid := (select auth.uid());
begin
  if new.date_of_birth > current_date or new.date_of_birth < date '1900-01-01' then
    raise exception 'Date of birth % is not possible.', new.date_of_birth;
  end if;
  if tg_op = 'INSERT' then
    if new.clinic_id is null then
      new.clinic_id := private.my_clinic_id();
    end if;
    new.created_at := now();
    if uid is not null then
      new.created_by := uid;
      if new.clinic_id is null then
        new.user_id := uid;   -- V1: a patient registering themselves
      else
        new.user_id := null;  -- linking a clinic record is a later flow
      end if;
    end if;
  else
    if new.id is distinct from old.id
       or new.clinic_id is distinct from old.clinic_id
       or new.created_at is distinct from old.created_at
       or new.created_by is distinct from old.created_by then
      raise exception 'Patient id, clinic and creation details cannot be changed.';
    end if;
    if uid is not null and new.user_id is distinct from old.user_id then
      raise exception 'The linked login cannot be changed from the app.';
    end if;
  end if;
  new.updated_at := now();
  new.updated_by := uid;
  return new;
end $$;

create trigger patients_before_write
  before insert or update on public.patients
  for each row execute function private.patients_before_write();

-- 4d. Visits: copy clinic from the patient, work out age, record who
--     and when, and whether staff or the patient entered it.
--     Runs as the user, so the patient must be visible to them.
create function private.visits_before_insert()
returns trigger language plpgsql set search_path = ''
as $$
declare
  uid uuid := (select auth.uid());
  pt  record;
begin
  select p.clinic_id, p.date_of_birth into pt
  from public.patients p where p.id = new.patient_id;
  if not found then
    raise exception 'Patient not found or not accessible.';
  end if;

  new.clinic_id := pt.clinic_id;
  if uid is not null then
    new.recorded_by := uid;
    new.recorded_at := now();
    new.source := case when private.is_staff_of(pt.clinic_id)
                       then 'clinician' else 'patient' end;
  end if;
  new.age_years := round(
    ((new.recorded_at at time zone 'Africa/Johannesburg')::date - pt.date_of_birth)
    / 365.25, 2);
  return new;
end $$;

create trigger visits_before_insert
  before insert on public.visits
  for each row execute function private.visits_before_insert();

-- 4e. Assessments: copy patient and clinic from the visit, record who
--     and when, and ALWAYS mark as 'unverified' (see section 7).
create function private.assessments_before_insert()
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
  if uid is not null then
    new.created_by := uid;
    new.created_at := now();
  end if;
  -- No trusted verification exists yet, so nothing may claim it.
  new.verification_status := 'unverified';
  return new;
end $$;

create trigger assessments_before_insert
  before insert on public.assessments
  for each row execute function private.assessments_before_insert();

-- 4f. Visits and assessments can never be changed or deleted (D7).
--     Corrections are made by adding a new record.
create function private.block_changes()
returns trigger language plpgsql set search_path = ''
as $$
begin
  raise exception '% records cannot be changed or deleted. Add a new record instead.',
    tg_table_name;
end $$;

create trigger visits_immutable
  before update or delete on public.visits
  for each row execute function private.block_changes();
create trigger visits_no_truncate
  before truncate on public.visits
  for each statement execute function private.block_changes();
create trigger assessments_immutable
  before update or delete on public.assessments
  for each row execute function private.block_changes();
create trigger assessments_no_truncate
  before truncate on public.assessments
  for each statement execute function private.block_changes();

-- Functions are not callable by anyone except where granted.
revoke all on all functions in schema private from public, anon, authenticated;
grant execute on function
  private.my_clinic_id(), private.is_staff_of(uuid),
  private.is_admin_of(uuid), private.is_own_patient(uuid)
  to authenticated;


-- ---------------------------------------------------------------------
-- 5. Table permissions
--    Supabase gives "anon" and "authenticated" full table rights by
--    default. Remove them all, then grant only what is needed.
--    No DELETE anywhere. No access at all when not logged in.
-- ---------------------------------------------------------------------
revoke all on public.clinics, public.profiles, public.patients,
              public.visits, public.assessments
  from anon, authenticated;

grant select on public.clinics to authenticated;

grant select on public.profiles to authenticated;
grant update (display_name, role, clinic_id, job_title) on public.profiles to authenticated;

grant select on public.patients to authenticated;
grant insert (clinic_id, file_number, full_name, date_of_birth, sex, conditions, medicines)
  on public.patients to authenticated;
grant update (file_number, full_name, date_of_birth, sex, conditions, medicines)
  on public.patients to authenticated;

grant select on public.visits to authenticated;
grant insert (patient_id, pregnant, pregnancy_weeks,
              bp_systolic, bp_diastolic, pulse, temperature_c,
              blood_sugar_mmol, blood_sugar_hi, oxygen_pct, weight_kg,
              symptoms, duration, conditions, medicines)
  on public.visits to authenticated;

grant select on public.assessments to authenticated;
grant insert (visit_id, audience, level, banner, reasons, reading_problems,
              notes, missing, signs_found, rules_version,
              ai_requested, ai_text, ai_error, ai_model,
              engine_key_id, engine_signature)
  on public.assessments to authenticated;


-- ---------------------------------------------------------------------
-- 6. Row Level Security
-- ---------------------------------------------------------------------
alter table public.clinics     enable row level security;
alter table public.profiles    enable row level security;
alter table public.patients    enable row level security;
alter table public.visits      enable row level security;
alter table public.assessments enable row level security;

-- clinics: staff see their clinic; a linked patient sees their clinic.
create policy clinics_select on public.clinics
  for select to authenticated
  using (
    (select private.is_staff_of(id))
    or exists (select 1 from public.patients pt
               where pt.clinic_id = clinics.id and pt.user_id = (select auth.uid()))
  );

-- profiles: see yourself, and staff see profiles in their own clinic.
create policy profiles_select on public.profiles
  for select to authenticated
  using (id = (select auth.uid()) or (select private.is_staff_of(clinic_id)));

create policy profiles_update_self on public.profiles
  for update to authenticated
  using (id = (select auth.uid()))
  with check (id = (select auth.uid()));

create policy profiles_update_by_admin on public.profiles
  for update to authenticated
  using ((select private.is_admin_of(clinic_id)))
  with check (clinic_id is null or (select private.is_admin_of(clinic_id)));

-- patients: staff of the clinic; a linked patient sees only their own.
create policy patients_select on public.patients
  for select to authenticated
  using ((select private.is_staff_of(clinic_id)) or user_id = (select auth.uid()));

create policy patients_insert on public.patients
  for insert to authenticated
  with check ((select private.is_staff_of(clinic_id)));

create policy patients_update on public.patients
  for update to authenticated
  using ((select private.is_staff_of(clinic_id)))
  with check ((select private.is_staff_of(clinic_id)));

-- V1 self-service: a patient creates and edits only their OWN record,
-- with no clinic. One record per login (user_id is unique).
create policy patients_insert_self on public.patients
  for insert to authenticated
  with check (clinic_id is null and user_id = (select auth.uid()));

create policy patients_update_self on public.patients
  for update to authenticated
  using (clinic_id is null and user_id = (select auth.uid()))
  with check (clinic_id is null and user_id = (select auth.uid()));

-- visits: staff of the clinic; a linked patient sees and adds their own.
create policy visits_select on public.visits
  for select to authenticated
  using ((select private.is_staff_of(clinic_id)) or (select private.is_own_patient(patient_id)));

create policy visits_insert_staff on public.visits
  for insert to authenticated
  with check (source = 'clinician' and (select private.is_staff_of(clinic_id)));

create policy visits_insert_patient on public.visits
  for insert to authenticated
  with check (source = 'patient' and (select private.is_own_patient(patient_id)));

-- assessments: staff see all for their clinic. Patients see ONLY
-- 'patient' versions of their own - never clinician-only results (D4).
create policy assessments_select_staff on public.assessments
  for select to authenticated
  using ((select private.is_staff_of(clinic_id)));

create policy assessments_select_patient on public.assessments
  for select to authenticated
  using (audience = 'patient' and (select private.is_own_patient(patient_id)));

create policy assessments_insert_staff on public.assessments
  for insert to authenticated
  with check ((select private.is_staff_of(clinic_id)));

create policy assessments_insert_patient on public.assessments
  for insert to authenticated
  with check (audience = 'patient' and (select private.is_own_patient(patient_id)));

-- No UPDATE or DELETE policies on visits or assessments: forbidden.


-- ---------------------------------------------------------------------
-- 7. Engine verification - PREPARED, NOT IMPLEMENTED
--
-- Today any logged-in clinician (or patient, for their own 'patient'
-- assessments) can insert an assessment directly, without the engine.
-- Such a record is permanent and shows created_by, but its content is
-- NOT proven to come from the engine. That is why every row is forced
-- to verification_status = 'unverified', and apps must show that.
--
-- Planned (Step 2): the engine signs each result with a secret only the
-- engine and the database know (HMAC). This trigger then checks
-- engine_signature and only then sets 'engine_verified'. The secret
-- must never be in the app or on a phone.
-- =====================================================================
