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
7. **Patients don't see a disease list** in Phase 1 (see DECISIONS.md, D4).

## Before any real patient

- [ ] A doctor has reviewed and signed off every limit marked `[CHECK]`
      in `engine/clinic_assistant/rules.py`, `symptoms.py` and the prompts.
- [ ] POPIA review: consent wording, where data is stored (Supabase
      region), and operator agreements with Supabase and Anthropic.
- [ ] Advice on SAHPRA rules for medical-device software, especially
      for the patient-facing app.
- [ ] Tested on realistic cases with clinicians, including counting
      missed danger cases (false negatives).

## Changing a clinical limit

1. Change it in `rules.py` **and** in both prompts in `engine/prompts/`.
2. Add or update a test in `engine/tests/`.
3. Increase `RULES_VERSION` in `rules.py`. Every stored assessment
   records the version used.
4. Record who approved it, and why, in DECISIONS.md.
