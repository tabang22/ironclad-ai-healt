# IRONCLAD AI HEALTH

A clinical support tool for doctors and nurses in small South African
clinics. It helps the clinician think. It does not diagnose, and the
doctor always makes the final decision.

> **Not ready for real patients.** Every limit in
> `src/ironclad_engine/safety/rules.py` and `prompts/system_prompt.md` is a draft.
> A doctor must check and approve them, and the tool must be tested
> with the clinic, before it is used on real patients.

## How it works

1. **Safety check (on this computer, no AI).** `safety/rules.py` checks the
   readings against fixed limits: impossible readings, URGENT signs and
   PRIORITY signs. This works even with no internet.
2. **AI suggestion (Claude).** The patient details and the safety check
   result go to Claude (`claude-opus-5-5`). Claude returns possible
   causes, next steps and missing information in the format set by
   `prompts/system_prompt.md`. Claude is told never to remove a warning
   from the safety check.

The safety check is shown first, so a warning never depends on the AI.

## Project layout

All paths below are inside the `engine/` folder. The full design is in
[../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

```
engine/
  pyproject.toml               the engine's "ID card": name and tools it needs
  .env.example                 settings template (copy to .env)
  start.bat                    double-click to start the server
  src/ironclad_engine/         the engine's code (a Python "package")
    paths.py                   where the engine's folders are
    cli.py                     command-line app
    api/
      server.py                web server (FastAPI) + /api/check endpoint
      v1_api.py                V1 patient API (/api/v1/...)
      supabase_rest.py         talks to Supabase (logins, database)
    models/patient.py          patient record, JSON loading, text for Claude
    safety/rules.py            fixed-rule safety check (limits live here)
    ai/assistant.py            Claude API call
    intake/ trends/ knowledge/ differential/ audit/
                               empty for now; filled in later roadmap stages
  prompts/system_prompt.md     instructions for Claude
  web/                         old web pages (to be replaced by the Expo app)
  examples/                    made-up test patients
  tests/unit/                  automatic tests (no API key needed)
```

## Web and mobile app

Double-click `start.bat`, then open http://localhost:8000.

Or in PowerShell:

```powershell
.venv\Scripts\python.exe -m ironclad_engine.api.server          # this computer only
.venv\Scripts\python.exe -m ironclad_engine.api.server --lan    # also phones on the same Wi-Fi
```

With `--lan`, the server prints an address like `http://192.168.1.20:8000`.
Open that on the phone. Windows may ask to allow Python through the
firewall: allow it on **private** networks only. Anyone on that Wi-Fi can
open the app, so use it only on a trusted network and with test patients.

**Install on a phone's home screen** needs HTTPS (or localhost). Over
plain `http://192.168.x.x` the app works in the browser but cannot be
installed. Installing works once the app is hosted with HTTPS.

The API key stays on the server. The phone or browser never sees it.
Patient details are not saved in the browser.

### API

`POST /api/check` with the patient JSON (format below) plus
`"use_ai": true|false`. Returns `{"safety": {...}, "ai": {"text", "error"}}`.
`GET /api/health` says whether an API key is set.

## Setup (Windows)

1. Install Python 3.10 or newer from https://www.python.org/downloads/
   (tick "Add python.exe to PATH").
2. In PowerShell, in this folder:
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -e .
   ```
   (`-e .` installs the engine from `pyproject.toml` in "editable"
   mode: your code changes take effect without reinstalling.)
3. Copy `.env.example` to a new file named `.env` in this folder and
   fill in your Supabase details and (optionally) your Anthropic API
   key from https://console.anthropic.com. The engine reads `.env` when
   it starts. `.env` is never uploaded to GitHub.

## Use

```powershell
# From a patient file
python -m ironclad_engine.cli examples\urgent_bp_chest_pain.json

# Type the details in
python -m ironclad_engine.cli --interactive

# Safety check only (offline, no AI)
python -m ironclad_engine.cli examples\pregnant_headache.json --no-ai

# Run the tests
python -m unittest -v
```

### Patient file format

```json
{
  "file_number": "C-1042",
  "age": 58,
  "sex": "F",
  "pregnant": false,
  "pregnancy_weeks": null,
  "readings": {
    "bp": "150/95",
    "pulse": 88,
    "temperature_c": 36.9,
    "blood_sugar_mmol": 7.1,
    "oxygen_pct": 97,
    "weight_kg": 70
  },
  "symptoms": "headache, tired",
  "duration": "3 days",
  "conditions": ["hypertension"],
  "medicines": ["..."]
}
```

Leave out any reading that was not measured. Blood sugar can be `"HI"`
if the meter shows HI.

### Richer record (Stage 1a, all optional)

A full example is in
[examples/structured_abdominal_pain.json](examples/structured_abdominal_pain.json)
(made-up patient).

| Field | What it holds |
|---|---|
| `readings.respiratory_rate` | Breaths per minute |
| `readings.consciousness` | Alertness: `alert`, `new confusion`, `voice`, `pain` or `unresponsive` (the ACVPU scale) |
| `readings.on_oxygen` | `true` if the patient is receiving extra oxygen |
| `structured_symptoms` | List of symptoms: `name`, `present` (false = asked and absent), `site`, `duration_days`, `severity` (`mild`/`moderate`/`severe`), `onset`, `notes` |
| `exam_findings` | What the health worker found: `name`, `present`, `site`, `detail` |
| `conditions` | Plain names, or `name`, `status` (`active`/`past`/`unknown`), `since_year`, `notes` |
| `medicines` | Plain names, or `name`, `dose`, `frequency`, `notes` |
| `allergies` | Plain names, or `substance`, `reaction`, `severity` |
| `no_known_allergies` | `true` only if the patient was asked and has none |
| `risk_factors` | List, e.g. `"smoker"`, `"recent travel"` |

Misspelt field names and values outside the allowed lists are refused
with a clear message, so mistakes are never silently ignored.

The safety rules check danger words in the free text **and** in every
structured symptom and examination finding marked present. Reduced
alertness is passed on as "confusion" or "very drowsy". Breathing rate
is recorded and sent to Claude, but is not scored until Stage 2.

### Symptom list (Stage 1b)

The official list of symptoms lives in
[../knowledge/findings/symptoms.yaml](../knowledge/findings/symptoms.yaml)
(a draft, for clinician review). Each symptom has a permanent `id`, an
official name, other words people use ("tummy ache"), and which
follow-up questions to ask.

- Every structured symptom is matched to the list: "tummy ache" is
  saved as **Abdominal pain** (`abdominal-pain`), and the original words
  are kept in `entered_as` so the safety rules still see them.
- Symptoms not in the list are kept exactly as typed.
- `GET /api/symptoms` returns the list (the web page and, later, the
  phone app use it to show the symptom menu).
- The checker in `src/ironclad_engine/intake/catalogue.py` refuses the
  file if it has mistakes (duplicate words, links to unknown symptoms,
  missing fields). The tests run it on every change.

## Privacy

- There is no field for the patient's name or SA ID number. Do not type
  them into symptoms either.
- The file number is shown on screen only. It is never sent to Claude.
  A test checks this.
- The age, readings, symptoms, conditions and medicines **are sent to
  Anthropic's API**. Before real use, check this with your POPIA
  information officer: patient consent, a data processing agreement,
  and whether data may leave South Africa.
- Keep real patient files out of this folder, or in `patients/`, which
  git ignores.

## Known limits

- Symptom matching in the safety check is simple keyword matching. It
  ignores clauses that start with "no" or "denies", but it can miss
  signs written in other words or other languages. The AI and the
  nurse are the second and third checks.
- Child limits are only the general danger signs. Age-based child
  ranges for pulse, breathing and BP are not built in.
- If you change a limit, change it in **both** `safety/rules.py` and
  `prompts/system_prompt.md`, then run the tests.
