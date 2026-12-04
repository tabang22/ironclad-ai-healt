-- IRONCLAD HEALTH - migration 0004: a record of every AI request (Stage 5b).
--
-- Why: we must always be able to show what the AI was asked, what it
-- answered, what the automatic checks removed, and which versions of the
-- rules, knowledge base and AI instructions were used.
--
-- Privacy (POPIA): NO patient text is stored here. input_sha256 is a
-- fingerprint of exactly what was sent to the AI: it proves later what the
-- AI saw, without keeping the patient's details. No name, ID or file number
-- is ever sent to the AI in the first place.
--
-- Rules: anyone logged in may add a record about THEMSELVES (the database
-- fills in who, which clinic and when). You can read your own records; a
-- clinic admin can read their clinic's. Records can never be changed or
-- deleted (like visits and results, D7).
--
-- Safe to run on the live project: it only ADDS a new table.

create table public.ai_audit (
  id              uuid primary key default gen_random_uuid(),
  created_at      timestamptz not null default now(),
  user_id         uuid not null references auth.users (id),
  clinic_id       uuid references public.clinics (id),
  outcome         text not null check (outcome in ('answered', 'answered_with_removals', 'error')),
  model           text check (char_length(model) <= 100),
  prompt_version  text not null check (char_length(prompt_version) <= 40),
  rules_version   text not null check (char_length(rules_version) <= 40),
  kb_version      text check (char_length(kb_version) <= 40),
  input_sha256    text not null check (input_sha256 ~ '^[0-9a-f]{64}$'),
  safety_level    text check (safety_level in ('URGENT', 'PRIORITY', 'NONE')),
  possibility_ids text[] not null default '{}',
  raw_answer      jsonb,
  checked_answer  jsonb,
  removed         jsonb not null default '[]'::jsonb,
  error           text check (char_length(error) <= 300),
  input_tokens    integer check (input_tokens >= 0),
  output_tokens   integer check (output_tokens >= 0),
  duration_ms     integer check (duration_ms >= 0),
  constraint ai_audit_removed_is_list
    check (jsonb_typeof(removed) = 'array' and pg_column_size(removed) <= 20000),
  constraint ai_audit_answers_not_too_big
    check (pg_column_size(raw_answer) <= 50000 and pg_column_size(checked_answer) <= 50000),
  constraint ai_audit_error_has_message
    check (outcome <> 'error' or error is not null)
);

create index ai_audit_user_time on public.ai_audit (user_id, created_at desc);
create index ai_audit_clinic_time on public.ai_audit (clinic_id, created_at desc);

-- The database, not the app, decides who wrote the record and when.
create function private.ai_audit_before_insert()
returns trigger language plpgsql security definer set search_path = ''
as $$
begin
  if (select auth.uid()) is null then
    raise exception 'You must be logged in to add an AI record.';
  end if;
  new.user_id := (select auth.uid());
  new.clinic_id := private.my_clinic_id();
  new.created_at := now();
  return new;
end $$;

revoke all on function private.ai_audit_before_insert() from public, anon, authenticated;

create trigger ai_audit_fill_in
  before insert on public.ai_audit
  for each row execute function private.ai_audit_before_insert();

create trigger ai_audit_immutable
  before update or delete on public.ai_audit
  for each row execute function private.block_changes();
create trigger ai_audit_no_truncate
  before truncate on public.ai_audit
  for each statement execute function private.block_changes();

revoke all on public.ai_audit from public, anon, authenticated;
grant select on public.ai_audit to authenticated;
grant insert (outcome, model, prompt_version, rules_version, kb_version, input_sha256,
              safety_level, possibility_ids, raw_answer, checked_answer, removed, error,
              input_tokens, output_tokens, duration_ms)
  on public.ai_audit to authenticated;

alter table public.ai_audit enable row level security;

create policy ai_audit_insert on public.ai_audit
  for insert to authenticated
  with check (user_id = (select auth.uid()));

create policy ai_audit_select on public.ai_audit
  for select to authenticated
  using (user_id = (select auth.uid())
         or (clinic_id is not null and private.is_admin_of(clinic_id)));
