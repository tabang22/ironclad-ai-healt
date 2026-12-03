# Medical knowledge base

**Status: the symptom list exists (Stage 1b, draft). Conditions and sources come in Stage 3.**

This folder will hold Ironclad Health's structured medical knowledge:
conditions, the symptoms and findings linked to them, risk factors,
investigations, complications, and the sources every fact comes from.

Planned layout:

| Folder | What goes in it |
|---|---|
| `conditions/` | One file per condition (disease, infection, etc.) |
| `findings/` | One shared dictionary of symptoms, signs and reading patterns. **Exists:** [`findings/symptoms.yaml`](findings/symptoms.yaml), 20 draft symptoms focused on fever and infections |
| `sources/` | Every reference: title, publisher, edition, date, licence, link |

Rules that will apply from the first entry:

1. **No invented facts.** Every link between a finding and a condition
   points to a registered source. An automatic check refuses entries
   whose source does not exist.
2. **Licences are checked before content is copied** from any source.
3. **Every entry has a status:** `draft` → `clinician-reviewed` →
   `approved`. The engine treats drafts as unapproved.
4. **Every entry records who reviewed it and when**, and when it is next
   due for review.
5. **Changes are made through GitHub pull requests**, so the history
   shows exactly what the system "knew" on any date.

See [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md), Part C.
