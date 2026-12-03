# Ironclad Health

**Intelligence before deterioration.**

Ironclad Health is an AI-assisted clinical decision-support platform
for health workers. It looks at symptoms, readings, history, medicines
and allergies *together*, flags danger, tracks changes over time, and
suggests ranked possible explanations with the evidence for and against
each. It supports clinicians. It does not diagnose, and it does not
replace a doctor.

> **Status: Stage 0 of the [roadmap](docs/ROADMAP.md). Test data only.**
> All clinical limits are drafts and must be approved by a doctor before
> real use. See [docs/SAFETY.md](docs/SAFETY.md).

## What is in this repository

| Folder | What it is | Status |
|---|---|---|
| [engine/](engine/) | Python medical intelligence engine (FastAPI): safety rules, Claude, and the old web pages. Has its own tests. | Working |
| [knowledge/](knowledge/) | Medical knowledge base: conditions, findings, sources. | Planned (Stage 3) |
| [mobile/](mobile/) | Expo app (TypeScript) for health workers and patients. | Planned (Stages 6–7) |
| [supabase/](supabase/) | Database tables and security rules. | 0001 exists; more from Stage 1 |
| [docs/](docs/) | Roadmap, architecture, decisions and safety rules. | Working |
| `.github/workflows/` | Automatic tests on GitHub for every change (engine and database). | Ready |

Start with [docs/ROADMAP.md](docs/ROADMAP.md), then
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run V1 (patient app)

1. In Supabase (supabase.com), create a project. In **SQL Editor**, paste and
   run each file in [supabase/migrations/](supabase/migrations/) **once, in
   number order** (0001, then 0002, ...). Run only the ones not yet applied.
2. For quick testing: **Authentication > Sign In / Providers > Email**, turn
   off "Confirm email". (Otherwise each new account must click the email link.)
3. Copy `engine/.env.example` to `engine/.env` and fill in `SUPABASE_URL`
   (the project address, e.g. `https://abcd.supabase.co`, **without**
   `/rest/v1` at the end) and `SUPABASE_PUBLISHABLE_KEY` (Project Settings > API).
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
python -m venv .venv                                  # first time only
.venv\Scripts\python.exe -m pip install -e .          # first time only
.venv\Scripts\python.exe -m unittest                  # run the tests
.\start.bat                                           # old web pages on http://localhost:8000
```

Setup for each part is in that folder's README.
