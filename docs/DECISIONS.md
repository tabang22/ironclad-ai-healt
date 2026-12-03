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

### D11. Redesign: clinical decision support with differential diagnosis
**Decided by:** founder, 2026-12-02.
**What:** Ironclad Health becomes an AI-assisted clinical
decision-support platform for health workers. Beyond early warnings, it
suggests ranked possible explanations (a differential diagnosis) with
supporting and contradicting evidence, uncertainty, missing information
and suggested further assessments. It never confirms a diagnosis or
decides treatment. The stage plan in [ROADMAP.md](ROADMAP.md) is the
official plan; [ARCHITECTURE.md](ARCHITECTURE.md) describes the design.
**Keeps:** D3 (fixed rules decide urgency; the AI cannot lower it), D5,
D7. D4 stays in force (patients see no disease list) unless the founder
decides otherwise before Stage 7.

### D12. Python is the medical intelligence engine; TypeScript only for the app
**Decided by:** founder, 2026-12-02.
**What:** Python + FastAPI is the main foundation for all medical
analysis (confirms D2). The Expo / React Native app is written in
TypeScript. Supabase provides logins, database and Row Level Security.
Claude is called only from the engine server.
**Alternative rejected:** a TypeScript-only design (briefly chosen the
same day, then reversed). The existing tested engine is Python, and
Python is the standard for data and medical analysis work.

### D13. The earlier engine is restored and reorganised, not rewritten
**Decided by:** founder, 2026-12-02 (Stage 0).
**What:** the engine from Git commit `87a431f` (61 passing tests) was
restored and moved into `engine/src/ironclad_engine/`, grouped by job
(`safety/`, `models/`, `ai/`, `api/`). Only import lines and file
locations changed. `requirements.txt` was replaced by `pyproject.toml`
(same tools, standard format).
**Why:** working, tested code is the safest foundation. The new layout
gives each roadmap stage a clear home.

### D14. The knowledge base is versioned files with a source for every fact
**Decided by:** founder, 2026-12-02 (design; built in Stage 3).
**What:** medical knowledge lives in `knowledge/` as text files. Every
link between a finding and a condition names a registered source;
every entry records its status (draft / reviewed / approved), reviewer
and review dates. Source licences are checked before content is copied.
**Why:** no invented facts, a full history of what the system knew and
when, and a clinician approves every change.

### D15. Possibilities are ranked in bands, not percentages
**Decided by:** founder, 2026-12-02 (design; built in Stage 4).
**What:** "more likely", "possible", "less likely but dangerous — rule
out". No percentages.
**Why:** percentages without validated data would look precise but be
made up. Bands show uncertainty honestly.

### D16. Structured patient record; every symptom source reaches the safety rules
**Decided by:** founder, 2026-12-03 (Stage 1a).
**What:** the patient record gains breathing rate, alertness (ACVPU),
extra oxygen, structured symptoms (including symptoms asked about and
absent), examination findings, structured conditions, medicines,
allergies and risk factors. All are optional; old files still load.
The safety rules now check danger words in free text **and** in
structured symptoms and examination findings, and treat "new confusion"
as confusion and "voice / pain / unresponsive" as very drowsy.
`RULES_VERSION` raised to `2026.12-draft2`.
**Why:** a danger sign must be caught however it was entered. Without
this, a symptom picked from a list would have been invisible to the
rules.
**Needs clinician check:** the alertness-to-danger-word mapping (marked
`[CHECK]` in `models/patient.py`). Breathing rate is not scored until
Stage 2.

### D17. Infection possibilities from symptoms + readings are a core feature
**Decided by:** founder, 2026-12-03.
**What:** the engine will work out possible infections by looking at
symptoms, readings, examination findings and history **together**
(for example fever + fast breathing + cough + low oxygen), and rank
them with the evidence for and against each. **Fever and infections**
is the first clinical area of the knowledge base.
**Who sees it:** health workers only. Patients get the danger level,
what to do and emergency numbers (D4 kept).
**When:** roadmap order kept: symptom list (1b) and the rest of Stage 1,
stronger safety layer (Stage 2), then the infection knowledge base
(Stage 3) and the ranking engine (Stage 4).
**Why:** this is the heart of the founder's vision. Building the symptom
list and safety layer first means infection matching is built on solid,
structured data instead of being reworked later.

### D18. One official symptom list, shared by intake and the knowledge base
**Decided by:** founder, 2026-12-03 (Stage 1b).
**What:** symptoms are defined once in `knowledge/findings/symptoms.yaml`
(YAML: plain text a clinician can read). Each has a permanent id, an
official name, the other words people use, follow-up questions, and
related symptoms worth asking about. What a nurse types is matched to
it; the original words are kept. 20 starter symptoms, focused on fever
and infections, all marked **draft**. The web page shows them as a
Yes / No / not-asked picker.
**Why:** infection matching (Stages 3–4) needs "tummy ache" and
"abdominal pain" to be the same thing. Keeping the original words means
renaming can never hide a danger sign from the safety rules.
**New tool:** PyYAML (reads the YAML files).

### D19. Richer record in the database; history is never deleted; saves are all-or-nothing
**Decided by:** founder, 2026-12-03 (Stage 1c + 1d).
**What:** migration `0002_richer_patient_record.sql` adds:
- breathing rate, alertness and extra oxygen to visits, plus snapshots
  of allergies and risk factors at each visit;
- `visit_symptoms` and `visit_exam_findings` (permanent, like visits;
  details can be added only by the person who recorded the visit, within
  an hour; only staff add examination findings);
- `patient_conditions`, `patient_medicines`, `patient_allergies`: never
  deleted. A stopped item gets an end date; a mistake is marked "entered
  in error". A dose change ends the old entry and adds a new one;
- `record_visit()` and `save_patient_history()`, which save everything
  in one go and run as the logged-in user, so all security rules apply.
The database design is now tested automatically on a practice Postgres
database (`supabase/tests/`, PGlite), including the security rules.
**1d:** the engine's Supabase settings were moved to `engine/.env` (the
address had `/rest/v1/` wrongly on the end; the engine now ignores that
mistake).
**Why:** clinicians need a patient's history over time (what was
stopped, when a dose changed), and infection matching needs symptoms
stored one per row with their codes. Half-saved checks would be
misleading, so saving is all or nothing.

### D20. A proper "email confirmed" page and an Ironclad-branded sign-up email
**Decided by:** founder, 2026-12-03.
**What:** the link in the sign-up email now returns people to
`/app/confirmed`, an Ironclad page that confirms success (with a Log in
button) or explains an expired link. The page removes the login codes
Supabase adds to the address bar and does not use them; people log in
normally. The return address comes from `PUBLIC_APP_URL` in
`engine/.env` (or the current address on this computer) and must be in
Supabase's allowed Redirect URLs. A branded email template is in
`supabase/templates/confirm-signup.html`.
**Why:** the app will be shown to government partners; a broken page
after sign-up, or an email branded "Supabase", is not acceptable.
**Later (Stage 9):** a custom email sender (SMTP) so emails come from an
Ironclad address; Supabase's built-in sender is limited to a few emails
per hour and is meant for testing only.

