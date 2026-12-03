-- IRONCLAD HEALTH - migration 0003: keep the NEWS2 score, danger patterns
-- and changes over time with every saved safety result (Stage 2c).
--
-- Why: the record of a check must show everything the safety rules
-- found, not only the level and reasons. These were worked out but not
-- saved before this migration.
--
-- Safe to run on the live project: it only ADDS columns (with empty
-- defaults) to public.assessments. Nothing is changed or deleted.
-- Saved results still can never be edited or deleted (D7).
--
-- D4: a patient's copy of a result never holds the danger-pattern list
-- (possible conditions). The database refuses it, not only the app.

alter table public.assessments
  add column news2_total    smallint check (news2_total between 0 and 20),
  add column news2_complete boolean,
  add column news2_risk     text check (news2_risk in ('low', 'low-medium', 'medium', 'high')),
  add column patterns       jsonb not null default '[]'::jsonb,
  add column changes        jsonb not null default '[]'::jsonb;

alter table public.assessments
  add constraint assessments_patterns_is_list
    check (jsonb_typeof(patterns) = 'array' and pg_column_size(patterns) <= 20000),
  add constraint assessments_changes_is_list
    check (jsonb_typeof(changes) = 'array' and pg_column_size(changes) <= 20000),
  add constraint assessments_patient_copy_has_no_patterns
    check (audience <> 'patient' or patterns = '[]'::jsonb);

-- Logged-in users may fill the new columns when saving a result (the
-- existing security rules still decide WHICH results they may save).
grant insert (news2_total, news2_complete, news2_risk, patterns, changes)
  on public.assessments to authenticated;
