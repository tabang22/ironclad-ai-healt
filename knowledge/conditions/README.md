# Conditions

One file per condition: `<id>.yaml` (for example `pulmonary-tuberculosis.yaml`).
**First drafts added in Stage 3c (2026-12-03), from the PHC STG.** The
automatic checker refuses any fact whose source is not yet `permitted`.

## Format

The example below shows the **format only**. It is not medical content:
the `...` parts are placeholders.

```yaml
id: example-condition            # must match the file name
name: Example condition
category: infection              # first clinical area: fever and infections
icd10: A00                       # optional, e.g. A15 or A15.0
must_not_miss: true              # dangerous if missed: always shown when possible
age_group: all                   # optional: all (default) / adults / children - who the source section is for
status: draft                    # draft -> clinician-reviewed -> approved

findings:                        # at least one
  - finding: cough               # an id from findings/symptoms.yaml or findings/readings.yaml
    strength: strong             # strong / moderate / weak / against
    source: SRC-...              # an id from sources/sources.yaml (licence: permitted)
    where: "Chapter ..., section ..."   # where in the source
    note: ...                    # optional

risk_factors:                    # optional; each needs source + where
  - factor: ...
    source: SRC-...
    where: "..."

red_flags:                       # optional; findings that mean "act now"
  - finding: coughing-blood
    source: SRC-...
    where: "..."

investigations:                  # optional; tests the source recommends
  - test: ...
    source: SRC-...
    where: "..."

review:                          # ONLY when status is clinician-reviewed or approved
  reviewed_by: Dr ...
  registration: MP ...           # HPCSA / SANC number
  reviewed_on: 2027-01-15
  next_review: 2028-01-15
```

## Rules the checker enforces

1. Every finding, risk factor, red flag and test names a **registered source**
   and **where** in it.
2. That source's licence must be **`permitted`**.
3. Findings and red flags must exist in the symptom list or `readings.yaml`.
4. A `draft` has no review; a reviewed or approved entry must say who
   reviewed it (with registration number), when, and when it is due again.
5. No unknown fields, no duplicate names, the id matches the file name.

Check after every change: run the engine tests (`python -m unittest discover -s tests`).
