# Clinical case library (Stage 4b)

Made-up patients ("cases") with the answer we expect from Ironclad. The
test `tests/unit/test_cases.py` runs every case through the safety check
and the possible-illnesses engine, and fails if an answer changes.

**All patients are invented. No real patient data, ever.**

Each case is written from the textbook picture in the PHC Standard
Treatment Guidelines (the section is named in `based_on`). The
**expected answers are an Ironclad draft**: a clinician must check them
(`status: draft` -> `clinician-reviewed`). Later (Stage 10) this library
grows into the test set for clinical validation.

## Format

```yaml
id: malaria-classic            # must match the file name
title: Fever, chills and headache
based_on: "PHC STG 10.7 Malaria"
status: draft                  # draft -> clinician-reviewed
patient:                       # same format as the clinic page sends
  age: 30
  structured_symptoms:
    - {code: fever, name: Fever, present: true}
  readings: {temperature_c: 38.9}
expect:
  safety_level: URGENT         # optional: URGENT / PRIORITY / NONE (no danger found)
  first: malaria               # optional: the illness listed first
  includes: [typhoid-fever]    # optional: must be in the list
  excludes: [pneumonia-adult]  # optional: must NOT be in the list
  not_first: [tonsillitis-pharyngitis]  # optional
  danger_signs_for: [pneumonia-adult]   # optional: danger sign must show
  no_possibilities: true       # optional: the list must be empty
```
