# Database tests

These tests check the database design in [`../migrations/`](../migrations/)
**without touching the real Supabase project**. They:

1. start a practice Postgres database on this computer
   ([PGlite](https://pglite.dev), Postgres compiled to run inside Node.js);
2. add a tiny imitation of Supabase's login system
   ([`supabase_stub.sql`](supabase_stub.sql));
3. apply every migration in order (0001, 0002, ...);
4. act as different people (a patient, nurses at two clinics, someone not
   logged in) and check each can only do what they are allowed to.

## Run them

```powershell
cd supabase\tests
npm install     # first time only
npm test
```

GitHub runs them automatically on every change
([`.github/workflows/database-tests.yml`](../../.github/workflows/database-tests.yml)).

## Limits

PGlite is real Postgres, but the Supabase imitation is small. A passing
test means the SQL and security rules behave as intended; the real
project must still be checked after a migration is applied.
