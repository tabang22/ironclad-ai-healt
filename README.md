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

| Folder | What it is |
|---|---|
| [engine/](engine/) | Python service: the safety rules and the Claude AI. Has its own tests. |
| [mobile/](mobile/) | Expo app for iPhone, Android and web (patients and clinicians). |
| [supabase/](supabase/) | Database tables and security rules (logins and stored assessments). |
| [docs/](docs/) | How it fits together, why decisions were made, and safety rules. |

Start with [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start (engine only)

```powershell
cd engine
.venv\Scripts\python.exe -m unittest      # run the tests
.\start.bat                               # old clinician web page on http://localhost:8000
```

Setup for each part is in that folder's README.
