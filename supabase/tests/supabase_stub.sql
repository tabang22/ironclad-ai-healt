-- A tiny imitation of the parts of Supabase our migrations rely on, so
-- they can be tested on a practice Postgres database on this computer.
-- NEVER run this on the real Supabase project (it already has these).

create role anon nologin;
create role authenticated nologin;

-- Supabase's login system keeps users in auth.users, and auth.uid()
-- returns the id of whoever is logged in (taken from their login token).
create schema auth;
create table auth.users (
  id                  uuid primary key default gen_random_uuid(),
  email               text,
  raw_user_meta_data  jsonb not null default '{}'::jsonb
);
create function auth.uid() returns uuid language sql stable
as $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;

grant usage on schema auth to anon, authenticated;
grant execute on function auth.uid() to anon, authenticated;

-- Supabase gives the app roles full rights on new tables by default;
-- our migrations must take them away. Imitate that default here so the
-- tests prove the migrations really do.
grant usage on schema public to anon, authenticated;
alter default privileges in schema public grant all on tables to anon, authenticated;
alter default privileges in schema public grant all on sequences to anon, authenticated;
alter default privileges in schema public grant all on functions to anon, authenticated;
