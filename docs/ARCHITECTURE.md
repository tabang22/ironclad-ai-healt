# Architecture

This explains how Ironclad Health is built, in plain language.

## What exists today, and what is planned

| Part | Status |
|---|---|
| Engine: safety rules, Claude call, `/api/check`, tests | Working |
| Existing clinician web page (`engine/web/`), served by the engine | Working. Kept as it is (see D8). No login, test patients only. |
| Supabase database, logins and security rules (`supabase/`) | Planned, Step 1 |
| Engine connected to Supabase (login check, saving assessments) | Planned, Step 2 |
| Expo app (`mobile/`) | Planned, Step 3 onwards |

The picture below is the target design.

## The three parts

```
 ┌──────────────────────────┐
 │  Expo app                │  iPhone, Android, web browser
 │  (mobile/)               │  Patients and clinicians use this.
 └──────┬─────────────┬─────┘
        │             │
        │ 1. sign in, │ 2. "assess this patient"
        │ read history│    (sends the user's login token)
        ▼             ▼
 ┌──────────────┐  ┌──────────────────────────────┐
 │  Supabase    │  │  Engine (engine/)            │
 │  - logins    │◄─┤  - safety rules (no AI)      │
 │  - database  │ 3│  - Claude AI explanation     │
 │  - security  │  │  - symptom question list     │
 └──────────────┘  └──────────────────────────────┘
   3. engine saves the result using the same user's token
```

1. **Expo app** (`mobile/`). One codebase for iPhone, Android and web.
   It shows the screens and asks the questions. It holds no secrets.
2. **Supabase** (`supabase/`). Handles sign-in and stores profiles,
   patients and assessments. **Row Level Security** (database rules)
   decides who can see which rows: a patient sees only their own data,
   a clinician sees only their clinic's patients.
3. **Engine** (`engine/`). A Python service that:
   - runs the **safety check**: fixed rules, no AI, so a danger warning
     never depends on the AI;
   - asks **Claude** for a plain explanation (patients) or possible
     causes and next steps (clinicians);
   - serves the **symptom catalogue**: the symptom list and follow-up
     questions the app shows (planned);
   - keeps serving the **existing clinician web page** and its
     `/api/check` endpoint, unchanged. New features use new endpoints,
     so the web page keeps working.

There is only one backend: the engine. The Expo app and the web page
both use the same engine, and the same safety rules.

## Why the engine is separate

- The Claude API key must stay secret. It lives only on the engine.
- The safety rules are already written and tested in Python.
- Later phases (predictive models, trends over time) are easiest in
  Python, which is the standard language for that work.

## Security choices

- The engine does **not** hold Supabase's master key. It saves data
  using the signed-in user's own token, so the database rules still
  apply. Even a bug in the engine cannot write into another user's
  records.
- A user cannot make themselves a clinician. Only an admin can grant
  that role (to be described in `supabase/README.md`, Step 1).
- Secrets live in `.env` files that git ignores. The Claude key is
  only on the engine. The Supabase *publishable* (anon) key may be in
  the app, because the database rules protect the data. The Supabase
  *service_role* / *secret* key is never used in this project.
- No name or SA ID number is stored. Clinicians use a clinic file
  number. Assessments cannot be edited or deleted, which keeps an
  honest record.

## Where things are decided

| Thing | File | Status |
|---|---|---|
| Danger limits (URGENT / PRIORITY) | `engine/clinic_assistant/rules.py` | Exists |
| What Claude is told | `engine/prompts/system_prompt.md` (clinicians) | Exists |
| What Claude tells patients | `engine/prompts/patient.md` | Planned |
| Symptom questions | `engine/clinic_assistant/symptoms.py` | Planned |
| Existing web page | `engine/web/` | Exists |
| Engine settings template | `engine/.env.example` | Exists |
| Database tables and who can see what | `supabase/migrations/` | Planned |
| App screens | `mobile/app/` | Planned |
