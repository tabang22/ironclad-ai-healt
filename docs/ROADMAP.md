# Ironclad Health roadmap

**This is the official development plan.** The whole project is built
around it. Each stage ends with working, tested software and the
founder's approval before the next stage starts.

How the stages fit together technically is explained in
[ARCHITECTURE.md](ARCHITECTURE.md).

| # | Stage | What you'll have at the end | Status |
|---|---|---|---|
| 0 | **Restore and reorganise** | Old engine back from history in the new folder layout, all 61 tests passing, automatic testing on GitHub, docs updated. Nothing is rewritten, only moved. | Done (2026-12-03) |
| 1 | **Richer patient record** | Structured symptoms, history, medicines, allergies, examination findings. Database tables added (migration 0002) with security rules. | Done (2026-12-03): 1a–1d; migration 0002 applied to Supabase |
| 2 | **Stronger safety layer** | Combination danger rules, early-warning scores, trends over time. Every limit listed for clinician sign-off. | In progress: 2a (NEWS2 score) done 2026-12-03; 2b (danger patterns) done 2026-12-03; 2c (changes over time, migration 0003) done 2026-12-03; 2d (sign-off list, `docs/CLINICAL_SIGNOFF.md`) built 2026-12-03, awaiting review. Limits still need a clinical advisor's sign-off |
| 3 | **Knowledge base v0** | The format, the automatic checker and the source register. First 20–40 conditions for **fever and infections** (decision D17), drafted from the Standard Treatment Guidelines and reviewed by a clinician. | In progress: 3a (format, checker, source register) done 2026-12-03; 3b (licence check: STGs permitted while free, D27) done 2026-12-03; 3c (first 8 draft conditions from the PHC STG, D28) done 2026-12-03; 3d (printable review pack and review recording tool, D29) built 2026-12-04. Next: the doctor reviews; then more conditions towards 20-40 |
| 4 | **Differential engine v0** | Possible infections worked out from symptoms + readings together: ranked possibilities with supporting and contradicting evidence, missing information and must-not-miss flags, with no AI yet. Clinical case library started. | In progress: 4a (possible illnesses ranked from the knowledge base, no AI, D30) done 2026-12-04; 4b (case library of 13 made-up patients, D31) built 2026-12-04. Next: the doctor reviews the expected answers |
| 5 | **Claude reasoning layer** | Structured AI answers, checks on those answers, audit records, AI test runs | In progress: 5a (fixed answer form, new instructions, automatic checks, D32) done 2026-12-04; 5b (record of every AI request, migration 0004, D33) built 2026-12-04. Founder changes 2026-12-05: health workers get one "Check patient using AI" button with an AI top 3 (D35); patients get a "Safety check" with danger combinations, possible illnesses and specialist types (D34). Waiting: 5c AI test runs (needs an AI key) |
| 6 | **Mobile app: health workers** | Log in, patient list, intake, results screen, alerts | Not started |
| 7 | **Mobile app: patients** | Self-entry of readings and symptoms, simple guidance, emergency numbers (no disease list, per D4) | Not started |
| 8 | **Clinician dashboard and feedback** | Patients sorted by risk, alert review, histories, and an "agree / disagree" button that measures quality | Not started |
| 9 | **Security and compliance hardening** | Second login step, full audit log, POPIA documents, hosting decision, independent security test | Not started |
| 10 | **Clinical validation** | Larger case library → silent trial (with ethics approval) → formal study → SAHPRA process | Not started |
| 11 | **Scale** | More clinical areas, South African languages, offline use for poor connectivity, connection to health-information systems via international standards (HL7 FHIR) | Not started |

Stages 0–5 are mostly the Python engine. This is deliberate: the
engine is the heart of the product, and it is easiest to test before
screens are involved.

## Which engine folder each stage fills

| Stage | Main folders |
|---|---|
| 0 | everything (reorganise only) |
| 1 | `engine/src/ironclad_engine/models/`, `intake/`, `supabase/migrations/0002_*` |
| 2 | `engine/src/ironclad_engine/safety/`, `trends/` |
| 3 | `knowledge/`, `engine/src/ironclad_engine/knowledge/` |
| 4 | `engine/src/ironclad_engine/differential/`, `engine/tests/cases/` |
| 5 | `engine/src/ironclad_engine/ai/`, `audit/`, `engine/prompts/` |
| 6–8 | `mobile/` |
| 9 | `supabase/`, `docs/`, hosting |
| 10–11 | `engine/tests/cases/`, `knowledge/`, `mobile/` |

## Answered questions

- **Who sees possible conditions?** Health workers only; patients get
  the danger level and guidance (D4 kept, confirmed in D17,
  2026-12-03).
- **First clinical area?** Fever and infections (D17, 2026-12-03).
  Roadmap order kept: built in Stages 3–4.

## Open questions (founder to decide)

1. **Clinical advisor:** a doctor or clinical nurse practitioner to
   review rules and knowledge-base entries. Needed before Stage 2 limits
   can be approved, and before any real patient.
