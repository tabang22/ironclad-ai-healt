# Decision log

Important decisions, in plain language, newest at the bottom. Add a new
entry when an important choice is made. Don't rewrite old ones; add a
new entry that replaces them.

---

### D1. Patients and clinicians from the start
**Decided by:** founder.
**Why:** the vision covers both. One app with two roles avoids building
twice.
**Cost:** more safety work. See D4.

### D2. The intelligence stays a Python service
**Decided by:** founder, on recommendation.
**Why:** the safety rules already exist with tests. The Claude key must
stay on a server. Python suits the predictive models planned for Phase 4.
**Alternative rejected:** rewriting it as Supabase Edge Functions
(TypeScript). That means one less server, but a full rewrite, and ML
would be harder later.

### D3. Fixed safety rules run before the AI, and the AI cannot remove a warning
**Why:** danger warnings must be predictable, testable and work even
when the AI is down. The AI explains; the rules decide the alarm level.

### D4. No list of possible diseases shown to patients in Phase 1
**Why:** showing a member of the public "could be a heart attack" or
"could be TB" without a clinician can cause harm: false fear, or false
comfort that delays care. It also likely makes the app a medical device
needing SAHPRA approval.
**What patients get instead:** the safety level, *why* it was given,
what to tell their clinic, when to seek care, and emergency numbers
when urgent.
**Clinicians** get the possible-causes list.
**Revisit:** in Phase 3, after clinical validation and regulatory advice.

### D5. The engine writes to the database as the user, not as admin
**Why:** a bug or attack on the engine cannot reach other users' data,
because Supabase's security rules still apply.

### D6. No names or SA ID numbers stored
**Why:** POPIA treats health data as special personal information. Less
identifying data means less risk. Clinicians use clinic file numbers.

### D7. Assessments cannot be edited or deleted
**Why:** a trustworthy record of what was shown, and when. Corrections
are made by adding a new assessment.

### D8. A separate Expo app, and the existing web page is kept
**Decided by:** founder, 2026-12-02.
**What:** patients and clinicians get a new Expo app (`mobile/`). The
existing clinician web page (`engine/web/`) and its `/api/check`
endpoint stay as they are. Both use the same engine and the same
database. There is only one backend.
**Why:** the web page already works and is tested. Building next to it,
instead of replacing it, avoids breaking working functionality.

### D9. Supabase for database, logins and access control
**Decided by:** founder, 2026-12-02.
**What:** a hosted Supabase project (on supabase.com). Database rules
(Row Level Security) decide who can see what.
**Why:** one service gives the database, sign-in and security rules.
Hosted, so Docker and the Supabase command-line tool are not needed on
this computer.
**To decide before real patients:** the Supabase region (POPIA: where
the data is stored).

### D10. V1: patients register themselves and enter their own name
**Decided by:** founder, 2026-12-02.
**What:** the V1 patient app (`/app`) lets a person sign up, create their
own profile (full name, date of birth, sex, conditions, medicines) and
save checks. This replaces D6 for self-registered patients only;
clinic-registered patients still have no name stored. SA ID numbers are
still refused. V1 uses the fixed safety rules only, no AI.
