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
**Replaced for the patient screen by D34 (2026-12-05).**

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


### D21. NEWS2 early-warning score added to the fixed safety rules (Stage 2a)
**Decided by:** founder (Stage 2 plan), 2026-12-03. Limits await clinician sign-off.
**What:** `engine/src/ironclad_engine/safety/news2.py` works out the
National Early Warning Score 2 (Royal College of Physicians, 2017) from
breathing rate, oxygen (SpO2 scale 1), extra oxygen, systolic BP, pulse,
alertness (ACVPU) and temperature. Mapping to our levels [CHECK]:
total 5 or more -> URGENT; one measurement scoring 3 -> PRIORITY. NEWS2
can only raise the level, never lower it. If a measurement is missing,
the score is shown as "at least N - INCOMPLETE" and never called low
risk. Not used for under-16s or pregnancy (a note says which score to
use instead). SpO2 scale 2 (COPD with a set target) is not applied
automatically; a note is shown. The score is shown on the clinician
page and passed to the AI, which may not recalculate or lower it.
`RULES_VERSION` raised to `2026.12-draft3`. Breathing rate and alertness
are now listed as missing readings when not given.
**Why:** single limits miss patients who are moderately abnormal on
several readings at once (e.g. pulse 115, breathing 22, temperature
38.5 - each under the old limits, but NEWS2 5 = medium risk).
**Still to check:** the RCP licence/attribution terms for using NEWS2 in
a product (see D14); whether South Africa's SAEWS should be used instead
or alongside - for the clinical advisor to decide.

### D22. Everyone logs in; each account is a patient or a health worker
**Decided by:** founder, 2026-12-03.
**What:** the front door (`/`) is a log-in page. Creating an account
requires choosing **Patient** or **Health worker**; accounts made before
this choose once at their next log-in, and the choice cannot then be
changed by the user. Patients get the patient screens; health workers
are sent to `/clinic` (the clinician page, formerly `/`). The clinician
page stays hidden until the server confirms a logged-in health worker,
and `/api/check` (safety check + AI) refuses everyone else (401/403).
The login is checked with Supabase on each request, not just read.
The choice is stored in the Supabase account (`user_metadata.account_type`).
**Important limit:** choosing "health worker" only changes the screens.
It gives NO access to any patient's records: in the database a person
becomes a clinician only when the founder or a clinic admin sets their
role (0001, unchanged). Anyone can still sign up as a "health worker"
and use the clinician calculator and AI; proof of registration (e.g.
HPCSA / SANC number checked by an admin) is needed before real use.
**Why:** the clinician page and the paid AI were open to anyone who had
the address; everything is now behind an email login.
**Update (same day, founder):** the front door now asks "I am a Patient /
I am a Health worker" **every time** someone is logged out, before the
log-in form. The choice is sent with the log-in and must match the
account's type; if it does not, the log-in is refused with a message
saying which type the account is, and the session is ended. Accounts
made before account types keep the first choice made at log-in.

### D23. Dangerous combinations for fever and infections (Stage 2b)
**Decided by:** founder (Stage 2 plan; first clinical area fever and
infections), 2026-12-03. Patterns and limits await clinician sign-off.
**What:** `engine/src/ironclad_engine/safety/combinations.py` looks for
signs that are dangerous together, each taken from a published tool:
1. **Possible meningitis** - fever + stiff neck, or fever + reduced
   alertness + headache or rash -> URGENT (NICE NG240, 2024; for
   children WHO IMCI 2014, "very severe febrile disease").
2. **qSOFA** - with a sign of infection, 2 or more of: breathing 22+,
   reduced alertness, systolic BP 100 or lower -> URGENT (Sepsis-3,
   Singer et al., JAMA 2016).
3. **CRB-65** - cough or breathing symptoms with fever: confusion,
   breathing 30+, low BP (systolic under 90 or diastolic 60 or lower),
   age 65+. 3-4 -> URGENT, 1-2 -> PRIORITY, 0 -> shown only (Lim et al.,
   Thorax 2003; BTS 2009).
4. **TB symptom screen** - cough, fever, night sweats, weight loss:
   shown as "test for TB"; does not change the level (WHO 2021 Module 2;
   SA national TB guidelines).
Patterns can only raise the level. Missing readings are shown as "at
least" / "not measured". Children get pattern 1 only. New words are
recognised for fever, chills, stiff neck, rash, cough, coughing blood,
night sweats, weight loss and painful urination; on their own they do
not change the level. The health worker page shows a "Danger patterns"
card with the source of each; patients get the warning level and
reasons but not the pattern list or NEWS2 table (D4).
`RULES_VERSION` raised to `2026.12-draft4`.
**Why:** single limits miss people who are dangerously ill from a
combination (e.g. urine infection with breathing 22 and systolic 100 -
each under the old limits, but qSOFA 2).
**For the clinical advisor:** whether the TB screen should raise the
level to PRIORITY; whether the SA guidelines (e.g. Adult Primary Care,
APC) should replace any of these sources.
**Update (same day, founder):** every pattern must clearly state the
related infection(s), how urgent it is, and what to do. Each now shows
"Could be" (e.g. bacterial meningitis or meningococcal disease; sepsis
starting from a urine infection / chest infection / meningitis / unknown
source; community-acquired pneumonia; tuberculosis of the lungs),
"Urgency" (URGENT, PRIORITY, TB TEST or ASSESS, each with its meaning),
"Found" and "Action". Pattern 4 is named "TB check needed" with urgency
TB TEST (test at this visit). Patterns are listed most urgent first.
Infection names are taken from the same sources and are marked [CHECK].

### D24. Changes over time, and a fuller saved record (Stage 2c)
**Decided by:** founder (Stage 2 plan), 2026-12-03. Rules await
clinician sign-off.
**What:** `engine/src/ironclad_engine/trends/changes.py` compares a new
check with the patient's earlier saved checks (last ~6 months):
1. Oxygen fell 3 points or more since the last check -> PRIORITY (BTS
   oxygen guideline 2017). Not compared if extra oxygen changed.
2. NEWS2 rose 2 points or more since the last check -> PRIORITY.
   **This number is an Ironclad draft**: RCP NEWS2 2017 asks for the
   trend to be watched but sets no number. The clinical advisor must set it.
3. Weight fell more than 5% within 6 months -> shown, level unchanged
   (GLIM criteria 2019). It also counts as "weight loss" for the TB check.
4. Fever at this check and the one(s) just before -> shown, level unchanged.
"The last check" must be within 30 days (Ironclad draft). Impossible
earlier readings are ignored. Changes can only raise the level. If
earlier checks cannot be loaded, the check still runs with a note.
Works in the patient app now; the health worker page will use it once
health workers can open saved patient records (later stage).
**Database (migration 0003):** every saved result now also keeps the
NEWS2 total, whether it was complete, its risk band, the danger
patterns and the changes. A patient's copy may never hold the danger
patterns (possible conditions) - the database refuses it (D4).
`RULES_VERSION` raised to `2026.12-draft5`.
**Why:** a patient getting worse slowly can look "normal" at each
single check; comparing with earlier checks catches it.

### D25. One clinical sign-off list, built from the code (Stage 2d)
**Decided by:** founder (Stage 2 plan), 2026-12-03.
**What:** `engine/src/ironclad_engine/safety/signoff.py` lists every limit
and rule of the safety layer (72 items today: single readings, pregnancy,
children, impossible-reading ranges, NEWS2, dangerous combinations,
changes over time, symptom words). Each item shows the current value
(read from the code), what it does, its source, and its basis:
**published source**, **Ironclad draft** (no published number) or
**source not recorded** (the original engine's limits - to be checked
first against South African guidelines). It is written to
`docs/CLINICAL_SIGNOFF.md` with Approve / Change boxes and a signature
block, and shown printably to health workers at `/clinic/signoff`.
Tests fail if a limit is added to the code but not to the list, or if
the document is out of date.
**Why:** a clinician (and later the Department of Health) must be able to
see and approve every number the app uses, in one place, and the list
must never disagree with what the app actually does.
**Next:** a named clinical advisor signs it off (open question in
ROADMAP.md); approved changes follow `docs/SAFETY.md`.

### D26. Knowledge base format, checker and source register (Stage 3a)
**Decided by:** founder (Stage 3 plan), 2026-12-03.
**What:** `engine/src/ironclad_engine/knowledge/base.py` loads and checks
`knowledge/`: `kb.yaml` (version, now `2026.12-kb0`), the source register
`sources/sources.yaml`, the symptom list, `findings/readings.yaml` and one
file per condition in `conditions/`. The checker refuses the whole
knowledge base if any rule is broken:
1. every fact (finding, risk factor, red flag, test) names a registered
   source and **where** in it (chapter, section or page);
2. a source may only be used once its licence status is `permitted`,
   with who checked it, when, and what the terms allow;
3. a draft cannot claim a review; a reviewed or approved entry needs the
   reviewer's name, registration number, review date and next review date;
4. findings must exist in the symptom list or readings list; no unknown
   fields, duplicate ids or names.
Two sources are registered, both **unchecked**: the PHC STGs and EML
(7th edition 2020) and the Hospital Level (Adults) STGs and EML (6th
edition 2024), National Department of Health. So no medical content can
be added yet. A health worker page (`/clinic/knowledge`) shows the
register, the conditions and the checker's verdict.
**Why:** "no invented facts" and "licence before content" (D14) are
enforced by code, not by memory.
**Next (3b):** read each source's reproduction notice. A web search
reports the PHC edition allows reproduction free of charge and not for
profit - the founder must decide whether that fits Ironclad's plans.

### D27. Licence for the South African STGs and EML: permitted while free (Stage 3b)
**Decided by:** founder, 2026-12-03.
**What was checked:** the printed copyright notice (page 2) of the current
editions, read word for word: the **Primary Healthcare STGs and EML, 8th
edition 2024** and the **Hospital Level (Adults) STGs and EML, 6th
edition 2024**, both last updated March 2026 (the 2020 PHC and first
2024 Hospital printings carry the same notice). It says: *"Any part of
this material may be reproduced, copied or adapted to meet local needs,
without permission from the Committee or the Department of Health,
provided that the parts reproduced are distributed free of charge or at
no cost – not for profit."*
**Decision:** both books are `permitted` in the source register **on
condition that Ironclad is offered free of charge and not for profit**.
The register now points to the March 2026 versions (the 7th edition 2020
PHC entry was replaced: it is out of date) and stores each book's own
suggested citation. A test fails if the condition is removed.
**Before charging for anything:** get written permission from the
National Department of Health. A letter asking the Essential Drugs
Programme to confirm our use in writing is drafted in
`docs/letters/2026-12-ndoh-edp-confirmation-request.md` (not yet sent).
**Also noted:** the books state that "contributors and editors cannot be
held responsible for errors"; every entry still needs clinician review.
The books are updated often (NEMLC review cycle 2025-2029), so each
knowledge-base release must check for a newer version.
**This is not legal advice.** A lawyer should review the terms before
any paid offering.

### D28. First fever and infection conditions, drafted from the PHC STG (Stage 3c)
**Decided by:** Ironclad (draft), 2026-12-03, under the founder's
instruction to start Stage 3c. **Needs clinician review.**
**What was added:** 8 conditions in `knowledge/conditions/`, all `draft`:
adult pneumonia, adult pulmonary TB, acute meningitis, urinary tract
infection, malaria, typhoid fever, tick bite fever, tonsillitis and
pharyngitis. Also 4 reading findings in `knowledge/findings/readings.yaml`
(temperature 38 °C or higher; breathing rate 30 or more; systolic below
90; diastolic below 60). Knowledge base version `2026.12-kb1`.
**How:** every finding, risk factor, red flag and test was copied from
the text of the *PHC STGs and EML, 8th edition 2024 (updated March
2026)*, with its chapter, section and printed page. Nothing was added
from memory. Medicines and doses were **not** copied: Stage 3 is about
recognising conditions, not treating them.
**Ironclad's own judgement (must be reviewed):** the STG does not say
how strongly each finding points to a condition. The `strength` values
(strong / moderate / weak / against) are an Ironclad draft guess, and
each file says so. Some STG features are not yet in the symptom list
(e.g. the tick bite eschar, flank pain, jaundice); they are kept in notes.
**Why these 8:** common or dangerous fevers in South Africa, and each
has a clear STG section. More (towards 20-40) follow after review.
**Not used yet:** the conditions are only listed on the knowledge base
page. The engine starts using them in Stage 4.

### D29. How clinician reviews are done and recorded (Stage 3d)
**Decided by:** Ironclad (draft), 2026-12-04, under the founder's
instruction to start Stage 3d. The founder has found a doctor to review.
**What was built:**
1. A **printable review pack** (`/clinic/knowledge/review`, health
   workers only): every illness in full with plain symptom names, the
   guideline section and page for each line, "Agree / Change" boxes, an
   overall decision per illness, and name, registration and signature.
2. A **recording tool** (`python -m ironclad_engine.knowledge.review`)
   that marks an illness `clinician-reviewed` with the reviewer's name,
   registration number, date and next review (default one year).
**Rules:** draft -> clinician-reviewed -> approved, one step at a time;
no future dates; name and registration required; the change is undone
if the automatic checker fails. The signed paper is the evidence.
**Why paper first:** it works today, the doctor needs no account, and
it leaves a signed record. An online approve button needs a clinician
role and an audit log, which come in Stages 8-9.
Steps for the founder: `docs/CLINICAL_REVIEW.md`.

### D30. Possible illnesses worked out without AI (Stage 4a)
**Decided by:** Ironclad (draft), 2026-12-04, under the founder's
instruction to start Stage 4. **Needs clinician sign-off (section I).**
**What was built:** `engine/src/ironclad_engine/differential/`. For each
illness in the knowledge base it lists the signs that fit, the signs that
do not fit, danger signs present, questions still to ask, readings still
to measure, risk factors to ask about and the guideline's tests. Every
reason shows its STG section and page.
**How it ranks (Ironclad draft points):** a fitting sign adds 3 (strong),
2 (moderate) or 1 (weak); a "points away" sign present takes away 2; a
strong sign answered No takes away 1. An illness is shown if at least 1
sign fits. Illnesses with a danger sign present are listed first. The
points only set the order; they are listed on the sign-off list
(section I) for the clinician.
**Inputs:** the Yes / No symptom answers, plus typed text only where a
whole phrase exactly matches the symptom list ("fever, no cough"), plus
possible readings (impossible readings are ignored). A Yes always wins
over a No. Illnesses marked `age_group: adults` (new optional field) are
skipped for children.
**Safety:** health workers only (D4): shown on the clinic page, never in
the patient app. It never changes the safety level. Every result says
"DRAFT knowledge... not a diagnosis. The health worker decides." Not
saved to the database yet.
**Why no AI here:** the ranking must be predictable and testable, and
every reason traceable to the guideline. The AI (Stage 5) may explain
it later, but cannot change it.

### D31. Clinical case library, and two fixes it found (Stage 4b)
**Decided by:** Ironclad (draft), 2026-12-04, under the founder's
instruction to start Stage 4b. **Expected answers need clinician review.**
**What was built:** `engine/tests/cases/`: 13 made-up patients, each
written from a textbook picture in the PHC STG (section named in
`based_on`), with the expected answer (illness listed first, must / must
not be listed, danger signs, safety level). `tests/unit/test_cases.py`
runs them all on every test run (and on GitHub), and shows the whole
ranking when one fails.
**What the first run found, and the fixes:**
1. *Burning urine + fever + vomiting ranked malaria first.* Cause: the
   malaria page used plain "vomiting" for the STG's "repeated vomiting",
   and plain "shortness of breath" for "respiratory distress", as danger
   signs. Both were Ironclad mapping mistakes (3c). Removed as danger
   signs; kept in the malaria notes until the symptom list can record
   "repeated" or "distress". Knowledge base `2026.12-kb3`.
2. *Sore throat + fever, no cough was a four-way tie* decided by
   alphabetical order. New tie-breaker: equal points -> the illness with
   the bigger share of its expected signs fitting ("points away" signs
   are not counted as expected). On the sign-off list (I4).
**Noted for the doctor:** the STG tonsillitis section does not list
fever, so tonsillitis only wins this case on the tie-breaker. The doctor
may want fever added (with a source).
**Rule from now on:** a change to the knowledge base or the ranking must
keep every case passing. If a case's expected answer is wrong, change
the case only with a clinician's agreement and say why.

### D32. The AI answers in a fixed form, and every answer is checked (Stage 5a)
**Decided by:** Ironclad (draft), 2026-12-04, under the founder's
instruction to start Stage 5. **Check rules need clinician sign-off
(section J).**
**What changed:**
1. **New AI instructions** (`engine/prompts/system_prompt.md`, version
   `2026.12-p2`). The old ones repeated every danger number in words,
   which could drift from the code. Now the AI is told the safety
   check is final and is given the software's results (safety check +
   possible illnesses) instead.
2. **Fixed answer form** (structured output): summary; comments on
   listed illnesses (by exact id); up to 3 other possibilities NOT in
   the library (clearly labelled); questions to ask; missing
   information; extra warnings (can only raise concern).
3. **Automatic checks** (`engine/src/ironclad_engine/ai/checks.py`)
   before anyone sees the answer: a line is removed if it lowers
   urgency, sounds like a diagnosis, gives medicine doses or says to
   stop a medicine, or comments on an illness not in the list. Box sizes
   are limited. The screen says what was removed and why.
**Unchanged:** the AI cannot change the danger level or the list; it is
health workers only (D4); no name, ID or file number is sent; model
`claude-opus-5-5` with automatic fallback if it declines.
**Not yet:** an AI key on the server (the founder's decision: it is a
paid Anthropic account), audit records of each AI answer (5b), and AI
test runs on the case library (5c, costs money: needs approval).

### D33. A permanent record of every AI request (Stage 5b)
**Decided by:** Ironclad (draft), 2026-12-04, under the founder's
instruction to start Stage 5b.
**What was built:** table `public.ai_audit` (migration 0004) and
`engine/src/ironclad_engine/audit/ai_log.py`. Every time a health worker
asks for the AI, one row is saved: when, who and which clinic (filled in
by the database, not the app), outcome (answered / answered with
removals / error), model, AI instructions version, rules version,
knowledge-base version, safety level, the possible illnesses listed,
what the AI wrote, what was shown after the checks, what the checks
removed, the error message (e.g. "no API key"), size and time taken.
**Privacy (POPIA):** no patient text is stored. `input_sha256` is a
fingerprint of exactly what was sent to the AI, which proves what it saw
without keeping it. No name, ID or file number is ever sent to the AI.
The AI's own answer can mention symptoms, so access is limited: you see
your own records; a clinic admin sees the clinic's records.
**Rules:** records can never be changed or deleted (like visits and
results, D7). Saving uses the health worker's own login, so the
database security rules apply. If saving fails, the patient check still
works and the screen says the record was not saved.
**Not yet:** a screen to browse the records (Stage 8, clinician
dashboard). The full audit log for all actions is Stage 9.

### D34. Patients see the danger combinations, the possible illnesses and the type of specialist (replaces D4 for the patient screen)
**Decided by:** the founder, 2026-12-05 ("Full list like health
workers"; "Type of doctor + where to go").
**What patients now see** after a "Safety check" (the patient app's
check is now called that):
1. the danger level and why (unchanged);
2. each danger combination found (meningitis, sepsis, pneumonia, TB
   check), in plain words: what it CAN lead to, what was found, what to
   do;
3. the same ranked list of possible illnesses health workers see (from
   the knowledge base, no AI), with the signs that fit and do not fit
   and any danger signs;
4. for each, the TYPE of specialist (e.g. "chest (lung) specialist - a
   pulmonologist") and where to go first. Ironclad never names a real
   doctor; the clinic or GP refers.
**Safety rules kept:** "this is not a diagnosis" on every result; the
"where to go" wording is never calmer than the danger level; an illness
with a guideline danger sign gets at least "today" wording; children get
a children's doctor (paediatrician) first. The NEWS2 score table stays
for health workers only. Patterns are still NOT saved on a patient's
copy (database rule from migration 0003): they are shown, not stored.
**Risks the founder accepted** (the reasons for D4): false fear, false
comfort that delays care, self-diagnosis, and a likely higher SAHPRA
medical-device class. The knowledge is still DRAFT (no doctor has
reviewed it yet) and the screen says so.
**Draft content:** the specialist types and wording are an Ironclad
draft, on the sign-off list (section K) for the doctor to approve.
Code: `engine/src/ironclad_engine/patient_view/guide.py`.

### D35. Health workers: one button, "Check patient using AI", with a top 3
**Decided by:** the founder, 2026-12-05.
**What changed:** the health worker page has one action, "Check patient
using AI" (the "Safety check only" button was removed; the safety check
still runs first on every check and is still final). The AI answer
form changed (instructions `2026.12-p3`): the AI looks at the readings
(breathing rate, pulse, blood pressure, temperature, oxygen, sugar)
together with the symptoms and lists ALL possible illnesses and
infections worth considering (at most 10, inside or outside the
Ironclad library), then the 3 MOST LIKELY with reasons.
**New check:** if the software found danger signs for an illness and
the AI left it out of its top 3, the software adds a reminder so it is
not overlooked (sign-off item J6). All earlier checks still apply.
**Without an AI key** the page still shows the safety check and the
software's list; the AI box says "AI not available".
