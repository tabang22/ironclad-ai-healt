# Safety rules for building Ironclad Health

These rules apply to every change. If a change breaks one, it does not
ship.

## Non-negotiable

1. **The fixed rules decide the alarm level.** The AI may add concern,
   never remove it.
2. **Never say "you have" or "the patient has".** Use "could be" or
   "may be".
3. **Never tell anyone to stop, start or change a medicine,** and never
   give doses.
4. **Never say someone is fine.** Say "No danger signs found in the
   information given."
5. **URGENT for a patient always shows emergency numbers:** 10177
   (ambulance), 112 (from a mobile).
6. **Every result ends with:** "This is a suggestion, not a diagnosis."
7. **Patients don't see a disease list** (see DECISIONS.md, D4).
8. **Possibilities are never presented as diagnoses.** Every
   differential result is labelled "Possibilities for clinical
   assessment — not a diagnosis" and shows its uncertainty.
9. **The AI cannot remove a must-not-miss condition** or a red flag
   found by the rules or the knowledge base.
10. **No invented medical facts or references.** Every knowledge-base
    fact names a registered source (see DECISIONS.md, D14). Conditions
    the AI suggests from outside the knowledge base are labelled as such.
11. **Fake patient data only** until clinical review, ethics approval and
    regulatory steps are complete.

## Before any real patient

- [ ] A doctor has reviewed and signed off every limit marked `[CHECK]`
      in `engine/src/ironclad_engine/safety/rules.py` and
      `engine/src/ironclad_engine/models/patient.py`, and every prompt in
      `engine/prompts/` (today: `system_prompt.md`), plus `symptoms.py`
      once it exists.
- [ ] POPIA review: consent wording, where data is stored (Supabase
      region), and operator agreements with Supabase and Anthropic.
- [ ] Advice on SAHPRA rules for medical-device software, especially
      for the patient-facing app.
- [ ] Tested on realistic cases with clinicians, including counting
      missed danger cases (false negatives).

## Changing a clinical limit

1. Change it in the code where it lives (`safety/rules.py`, `safety/news2.py`,
   `safety/combinations.py` or `trends/changes.py`) **and** in every prompt in
   `engine/prompts/` that states it (today only `system_prompt.md`).
2. Add or update a test in `engine/tests/unit/`.
3. Increase `RULES_VERSION` in `safety/rules.py`. Every stored assessment
   records the version used.
4. Regenerate the sign-off list: `python -m ironclad_engine.safety.signoff --write`
   (updates `docs/CLINICAL_SIGNOFF.md`). A new limit must also be added to
   `safety/signoff.py` - the tests fail until it is.
5. Record who approved it, and why, in DECISIONS.md.

The full list of limits for clinical sign-off is `docs/CLINICAL_SIGNOFF.md`
(printable in the app at `/clinic/signoff` for health workers).
