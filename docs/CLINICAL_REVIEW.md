# How a clinician reviews the knowledge base

Ironclad's knowledge base (the "picture book" of illnesses) starts as
**draft**. Nothing is used with patients until a registered clinician
has reviewed it (decisions D14, D28, D29).

## The steps

1. **Print the pack.** Log in as a health worker, open
   `/clinic/knowledge` and click **Open the clinician review pack**, then
   **Print / save as PDF**. It shows every illness in full: signs, how
   strong we *guess* each sign is, risk factors, danger signs and tests,
   each with the guideline section and page.
2. **The clinician marks it.** For each line: *Agree*, or write the
   change. For each illness: *Accept as it is*, *Accept with my changes*
   or *Do not use yet*. Name, registration number (HPCSA / SANC),
   signature and date at the end.
3. **Make the changes.** Edit the condition files in
   `knowledge/conditions/` to match the clinician's changes. Run the
   tests. If the changes are large, print the pack again and show them.
4. **Record the review**, one illness at a time, only for illnesses the
   clinician accepted:

   ```
   cd engine
   .venv/Scripts/python.exe -m ironclad_engine.knowledge.review malaria --by "Dr Full Name" --registration "MP 0000000" --on 2026-12-10
   ```

   This sets `status: clinician-reviewed` and writes the `review:` part
   (who, registration, date, next review in one year). It refuses a
   future date, a missing name or number, and any change that would
   break the automatic checker (the file is then left as it was).
   `--list` shows every illness's status.
5. **Raise the version** in `knowledge/kb.yaml`, run the tests, and keep
   the signed paper (or PDF) safely: it is the evidence of the review.
6. **Approved** is a second, later step (`--status approved`), only
   after a clinician-reviewed entry has been checked again (for example
   against test cases in Stage 4). The tool will not jump from draft
   straight to approved.

## Not yet covered

- The **number rules** (`knowledge/findings/readings.yaml`) are in the
  pack, but recording their review is still done by editing the file.
- Reviews are recorded by the founder from the signed paper. A
  log-in-and-approve screen for the clinician comes later (Stage 8).
