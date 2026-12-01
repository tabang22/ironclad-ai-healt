# IRONCLAD AI HEALTH

A clinical support tool for doctors and nurses in small South African
clinics. It helps the clinician think. It does not diagnose, and the
doctor always makes the final decision.

> **Not ready for real patients.** Every limit in
> `clinic_assistant/rules.py` and `prompts/system_prompt.md` is a draft.
> A doctor must check and approve them, and the tool must be tested
> with the clinic, before it is used on real patients.

## How it works

1. **Safety check (on this computer, no AI).** `rules.py` checks the
   readings against fixed limits: impossible readings, URGENT signs and
   PRIORITY signs. This works even with no internet.
2. **AI suggestion (Claude).** The patient details and the safety check
   result go to Claude (`claude-opus-5-5`). Claude returns possible
   causes, next steps and missing information in the format set by
   `prompts/system_prompt.md`. Claude is told never to remove a warning
   from the safety check.

The safety check is shown first, so a warning never depends on the AI.

## Project layout

All paths below are inside the `engine/` folder.

```
engine/
  .env.example                 settings template (copy to .env; not read yet)
  start.bat                    double-click to start the web app
  server.py                    web server (FastAPI) + /api/check endpoint
  web/
    index.html                 the app screen (works on phone and computer)
    static/app.js, styles.css  app logic and look
    static/icon.svg            app icon
    manifest.webmanifest, sw.js  "install to home screen" support
  main.py                      command-line app
  prompts/system_prompt.md     instructions for Claude
  clinic_assistant/
    patient.py                 patient record, JSON loading, text for Claude
    rules.py                   fixed-rule safety check (limits live here)
    assistant.py               Claude API call
  examples/                    made-up test patients
  tests/                       tests (no API key needed)
```

## Web and mobile app

Double-click `start.bat`, then open http://localhost:8000.

Or in PowerShell:

```powershell
.venv\Scripts\python.exe server.py          # this computer only
.venv\Scripts\python.exe server.py --lan    # also phones on the same Wi-Fi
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
   pip install -r requirements.txt
   ```
3. Set your Anthropic API key (from https://console.anthropic.com):
   ```powershell
   $env:ANTHROPIC_API_KEY = "sk-ant-..."
   ```
   This lasts until you close PowerShell. (`.env.example` shows the
   settings the engine will read from a `.env` file. That reading is
   added in Step 2. Until then, use the command above.)

## Use

```powershell
# From a patient file
python main.py examples\urgent_bp_chest_pain.json

# Type the details in
python main.py --interactive

# Safety check only (offline, no AI)
python main.py examples\pregnant_headache.json --no-ai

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
- If you change a limit, change it in **both** `rules.py` and
  `prompts/system_prompt.md`, then run the tests.
