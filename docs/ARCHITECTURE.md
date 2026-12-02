# Architecture

How Ironclad Health is built, in plain language. The order in which it
is built is in [ROADMAP.md](ROADMAP.md). That roadmap is the plan;
this file explains the design that each stage builds towards.

> **Status: Stage 0. Test data only.** Nothing here may be used on real
> patients until clinical review, ethics approval and regulatory steps
> are complete. See [SAFETY.md](SAFETY.md).

## 1. What Ironclad Health is

An AI-assisted **clinical decision-support platform** for healthcare
workers. It collects symptoms, vital signs, medical history, medicines,
allergies and examination findings. It then:

- flags dangerous situations that need urgent professional assessment;
- tracks changes in a patient's readings over time;
- suggests a **ranked list of possible explanations** (a differential
  diagnosis), with supporting evidence, contradicting evidence,
  uncertainty, missing information and suggested further assessments.

It **supports** clinicians. It never confirms a diagnosis or decides
treatment.

## 2. The one rule everything is built around

**Fixed, tested rules decide urgency. The AI explains and suggests, but
can never lower an alarm or hide a dangerous possibility.**

The rules give the same answer every time and can be tested and
approved by a clinician. The AI is powerful but can be wrong in
unpredictable ways, so it is never the only thing deciding who is
urgent.

## 3. The big picture

```
┌─────────────────────┐
│  MOBILE APP (Expo)  │  Health workers: intake, results, alerts, patient list
│  TypeScript         │  Patients: own readings & symptoms, simple guidance
└───┬─────────────┬───┘
    │ ① log in,   │ ② "analyse this patient"
    │ read/write  │    (carries the user's login pass)
    │ own data    │
    ▼             ▼
┌─────────────┐  ┌────────────────────────────────────────────┐
│  SUPABASE   │◄─┤  PYTHON ENGINE (FastAPI)                   │
│  logins     │ ③│  1 Intake & cleaning                       │
│  database   │  │  2 Safety layer (fixed rules, no AI)       │
│  security   │  │  3 Trend analysis (changes over time)      │
│  rules      │  │  4 Knowledge-base matching (differential)  │
└─────────────┘  │  5 Claude reasoning (explain, refine)  ────┼──► CLAUDE
                 │  6 Checks on the AI's answer               │    (Anthropic)
                 │  7 Save result + audit record              │
                 └────────────────────────────────────────────┘
                              ▲
                  ┌───────────┴───────────┐
                  │  KNOWLEDGE BASE       │  Conditions, findings, sources,
                  │  (files in GitHub)    │  reviewers, review dates
                  └───────────────────────┘
```

## 4. What each technology does

| Technology | Everyday comparison | Its job |
|---|---|---|
| **Expo / React Native** | The front desk | The phone app (Android and iPhone from one codebase). Holds **no secrets**. |
| **TypeScript** | A careful spelling-checker for code | The language of the app. Catches mistakes before the app runs. |
| **Supabase** | A locked filing room with a guard | Logins and the database. **Row Level Security** rules inside the database decide who sees which records, even if the app has a bug. |
| **Python** | The specialist's brain | All medical analysis: the main foundation of the system. |
| **FastAPI** | The specialist's appointment desk | Lets the app send requests to the engine. Checks who is asking first. |
| **Claude** | A very well-read assistant | Explains, weighs evidence, suggests what is missing. Advises only. |
| **GitHub** | A safe with a full history book | Stores every version, records who changed what, runs the tests automatically on every change. |

## 5. How the parts talk to each other

1. **Log in.** The health worker logs in on the app. Supabase gives the
   app a **login pass** (a "token") that proves who they are and expires.
2. **Enter data.** Symptoms, vitals, history, medicines and allergies
   are saved straight into Supabase. Security rules allow this only for
   the worker's own clinic.
3. **Ask for analysis.** The app sends the engine "analyse patient X"
   plus the login pass, over an encrypted connection.
4. **The engine checks first.** It confirms the pass is genuine and then
   reads the data **as that user**, so the database security rules still
   apply. A bug in the engine cannot reach other patients (decision D5).
5. **Analysis.** The engine runs the seven stages (section 7).
6. **Claude.** The engine sends the case to Claude **without name, ID
   number or file number**. The Claude key lives **only on the engine
   server**.
7. **Save and show.** The result and an audit record are saved. Urgent
   results create an alert for the clinic's health workers.

## 6. The medical knowledge base

A structured, checkable medical library, kept as text files in the
`knowledge/` folder. **It is not the AI's memory.** Every fact has a
source, a reviewer and a review date.

**Why files in GitHub, not only the database:** every change is
reviewed before it is accepted (like tracked changes), the history shows
exactly what the system "knew" on any date, and each release gets a
version number that is stored with every analysis.

**Building blocks:**

- **Conditions:** diseases, infections and other causes of illness.
- **Findings:** one shared dictionary of symptoms, signs and reading
  patterns, so "fever" means the same thing everywhere.
- **Links between them:** how strongly a finding points towards or away
  from a condition, plus risk factors, red flags, complications,
  investigations and related conditions.
- **Sources:** title, publisher, edition, date, licence and link.
- **Codes:** international codes (for example ICD-10, used in South
  Africa) where available, so the system can connect to other systems
  later.

**Example of the format** (format only: *not* reviewed medical content):

```yaml
id: pulmonary-tuberculosis
name: Pulmonary tuberculosis
category: infection
must_not_miss: true          # dangerous if missed: always surfaced when plausible
status: draft                # draft → clinician-reviewed → approved
findings:
  - finding: cough-2-weeks-or-more
    strength: strong         # strong / moderate / weak / against
    source: SRC-NDOH-STG-PHC # must point to a registered source
risk_factors: [hiv-positive, household-tb-contact]
red_flags: [coughing-blood, low-oxygen]
investigations: [sputum-test, chest-x-ray]
review:
  reviewed_by: (clinician name + registration number)
  reviewed_on: (date)
  next_review: (date)
```

**Sources.** The first choice is the South African **Standard Treatment
Guidelines and Essential Medicines List** (National Department of
Health), followed by WHO guidelines such as IMCI (childhood illness).
**Each licence is checked before structured content is copied.**
Commercial references (for example BMJ Best Practice, UpToDate) would
need paid agreements.

**No invented facts.** Claude may help *draft* an entry from a source
document, but drafts are marked `draft` and the engine treats them as
unapproved until a qualified clinician approves them. An automatic
checker refuses any entry whose source is not registered.

**Honest about its limits.** The knowledge base will never contain all
of medicine. Every result lists which conditions were considered, so a
gap is visible rather than hidden.

## 7. How an analysis works: the seven stages

| Stage | Folder | Uses AI? | What it does |
|---|---|---|---|
| 1 Intake | `intake/` | Only to read free text (confirmed by the worker) | Structured symptoms; impossible readings flagged as typing errors |
| 2 Safety | `safety/` | **No** | Single dangerous readings, dangerous **combinations**, early-warning scores (after clinician approval). Gives URGENT / PRIORITY / ROUTINE. **Nothing later can lower it.** |
| 3 Trends | `trends/` | No | Compares readings with the patient's own earlier readings. A worsening trend can raise the level. |
| 4 Differential | `differential/` | **No** | Matches the case against the knowledge base: supporting findings, contradicting findings, missing information, risk factors, local prevalence. Every point traceable to a source. |
| 5 Reasoning | `ai/` | Yes | Claude explains each possibility, weighs evidence, suggests next questions and tests, and may propose conditions not in the knowledge base, which are labelled **"AI-suggested, not from the reviewed knowledge base"**. Answers come in a fixed format. |
| 6 AI checks | `ai/` | No | Rejects answers that lower urgency, drop a must-not-miss condition, say "the patient has…", give doses or treatment, or cite sources that do not exist. If Claude fails, stages 2–4 still show. |
| 7 Audit | `audit/` | No | Saves inputs, result, rules version, knowledge-base version, Claude model and prompt version, time and user. Records cannot be edited. |

**Ranking uses bands, not percentages:** "more likely", "possible",
"less likely but dangerous — rule out". A figure like "73%" would sound
scientific but would be made up; honest probabilities need validated
data first.

**Combined analysis** comes from: multi-finding danger rules
(stage 2); conditions ranking highly only when *several* findings match
(stage 4); context such as pregnancy, age and existing conditions
changing what a reading means; trends against the patient's own
baseline (stage 3); and Claude's whole-case view, which may only *add*
concern (stage 5).

Every result is labelled: **"Possibilities for clinical assessment —
not a diagnosis."**

## 8. Testing accuracy and safety

| Layer | What it proves | When |
|---|---|---|
| 1 Code tests | Every rule behaves exactly as written | Every change, automatically on GitHub |
| 2 Knowledge-base checks | Every entry has a real source, reviewer and date | Every change |
| 3 Clinical case library | Fake but realistic cases with expected urgency and must-appear conditions. Measures must-not-miss recall (target ≈100%), correct answer in top 5, under-called urgent cases. | Every change; a drop blocks release |
| 4 AI checks | Answer format, forbidden phrases, no lowered urgency, consistency; clinician spot-checks | Every release and every model/prompt change |
| 5 Published cases | Comparison with published symptom-checker test cases (e.g. Semigran et al., *BMJ* 2015) | Periodically |
| 6 Silent trial | Runs alongside clinicians without affecting care; compared afterwards | Needs ethics approval |
| 7 Formal study | Evidence for SAHPRA and Department of Health evaluation | Later |

Process standards adopted gradually: risk management (ISO 14971),
software life cycle (IEC 62304), and later a quality management
system (ISO 13485).

## 9. Security and South African requirements

- Supabase logins; a second login step for health workers (Stage 9).
- Row Level Security on every table. Roles: patient, health worker,
  clinic admin, system admin. Users cannot give themselves a role.
- The Claude key and any privileged database key live **only on the
  engine server**, never in the app. The Supabase *publishable* key may
  be in the app because the security rules protect the data.
- Claude never receives names, ID numbers or file numbers.
- Permanent audit log; analyses cannot be edited (corrections are new
  records).
- **POPIA** (health data is "special personal information"): consent
  wording, minimum data, **where data is stored** (Supabase region and
  engine hosting), data-processing agreements with Supabase and
  Anthropic, a breach-response plan.
- **SAHPRA:** software suggesting possible diagnoses is very likely a
  regulated medical device. Get a regulatory opinion before any
  real-patient pilot.
- **Fake data only** until clinical, ethics and regulatory approvals.

## 10. Folder structure

```
IRONCLAD AI HEALTH/
├── README.md                  What the project is, how to run it
├── .gitignore                 Files Git must never upload (secrets etc.)
├── .github/workflows/         Automatic tests on every change
├── docs/
│   ├── ROADMAP.md             The official stage plan (0–11)
│   ├── ARCHITECTURE.md        This file
│   ├── DECISIONS.md           Decision log
│   └── SAFETY.md              Non-negotiable safety rules
├── engine/                    🐍 Python medical intelligence engine
│   ├── pyproject.toml         The engine's "ID card" and tool list
│   ├── start.bat              Double-click to start the engine
│   ├── src/ironclad_engine/
│   │   ├── paths.py           Where the engine's folders are
│   │   ├── cli.py             Command-line tool
│   │   ├── api/               FastAPI server, V1 API, Supabase client
│   │   ├── models/            Shape of a patient record
│   │   ├── intake/            Stage 1 (planned)
│   │   ├── safety/            Stage 2: fixed rules (rules.py)
│   │   ├── trends/            Stage 3 (planned)
│   │   ├── knowledge/         Knowledge-base loader (planned)
│   │   ├── differential/      Stage 4 (planned)
│   │   ├── ai/                Stages 5–6: Claude
│   │   └── audit/             Stage 7 (planned)
│   ├── prompts/               Instructions for Claude
│   ├── examples/              Made-up test patients
│   ├── web/                   Old web pages (to be replaced by mobile/)
│   └── tests/
│       ├── unit/              Automatic code tests (61 today)
│       └── cases/             Clinical case library (Stage 4)
├── knowledge/                 📚 Medical knowledge base (Stage 3)
├── mobile/                    📱 Expo app (Stages 6–7)
└── supabase/migrations/       Database design, numbered in order
```

## 11. What came from the earlier version

Stage 0 restored the earlier engine (Git commit `87a431f`) and moved it
into this layout without changing what it does.

| Earlier part | Now | Plan |
|---|---|---|
| `clinic_assistant/rules.py` | `safety/rules.py` | Core of the safety layer; expanded in Stage 2 |
| `clinic_assistant/patient.py` | `models/patient.py` | Expanded in Stage 1 |
| `clinic_assistant/assistant.py` | `ai/assistant.py` | Upgraded to structured answers in Stage 5 |
| `server.py`, `v1_api.py`, `supabase_rest.py` | `api/` | Kept; the V1 API's browser-cookie login will move to app login tokens in Stage 6 |
| `main.py` | `cli.py` | Kept |
| `web/` | `engine/web/` | Kept until the Expo app replaces it |
| `requirements.txt` | `pyproject.toml` | Same tools, now in the standard Python format |
| 61 tests | `tests/unit/` | All kept, all passing |
| `supabase/migrations/0001` | unchanged | Extended by 0002+ from Stage 1 |

**Known weakness to replace:** symptom detection by keyword search in
free text. From Stage 1 structured symptom entry becomes the main
method; keyword search stays as a backup safety net.
