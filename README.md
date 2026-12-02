# Ironclad Health

**Intelligence before deterioration.**

Ironclad Health is a health intelligence platform. It looks at readings,
symptoms and history *together*, raises a clear warning when something
looks dangerous, and explains *why*. It supports clinicians and patients.
It does not diagnose, and it does not replace a doctor.

> **Status: Phase 1 (Foundation). Test data only.** All clinical limits
> are drafts and must be approved by a doctor before real use. See
> [docs/SAFETY.md](docs/SAFETY.md).

## What is in this repository

| Folder | What it is | Status |
|---|---|---|
| [engine/](engine/) | Python service: the safety rules, the Claude AI, and the existing clinician web page. Has its own tests. | Working |
| `mobile/` | Expo app for iPhone, Android and web (patients and clinicians). | Planned (Step 3) |
| `supabase/` | Database tables and security rules (logins and stored assessments). | Planned (Step 1) |
| [docs/](docs/) | How it fits together, why decisions were made, and safety rules. | Working |

Start with [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run V1 (patient app)

1. In Supabase (supabase.com), create a project. In **SQL Editor**, paste and
   run [supabase/migrations/0001_initial_schema.sql](supabase/migrations/0001_initial_schema.sql) once.
2. For quick testing: **Authentication > Sign In / Providers > Email**, turn
   off "Confirm email". (Otherwise each new account must click the email link.)
3. Copy `engine/.env.example` to `engine/.env` and fill in `SUPABASE_URL`
   and `SUPABASE_PUBLISHABLE_KEY` (Project Settings > API).
4. Double-click `engine/start.bat` and open http://localhost:8000/app

The original clinician page is still at http://localhost:8000

## Settings and secrets

Each part keeps its settings in a `.env` file in its own folder. Copy
the `.env.example` file to `.env` and fill it in. `.env` files are
listed in `.gitignore` and are never uploaded. See
[engine/.env.example](engine/.env.example).

## Quick start (engine only)

```powershell
cd engine
.venv\Scripts\python.exe -m unittest      # run the tests
.\start.bat                               # old clinician web page on http://localhost:8000
```

Setup for each part is in that folder's README.
