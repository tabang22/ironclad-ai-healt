# Medical knowledge base

**Status (Stage 3a): the format, the automatic checker and the source register exist. No conditions yet: they come after a source's licence is checked (3b, 3c).**

This folder will hold Ironclad Health's structured medical knowledge:
conditions, the symptoms and findings linked to them, risk factors,
investigations, complications, and the sources every fact comes from.

Planned layout:

| Folder | What goes in it |
|---|---|
| `kb.yaml` | The knowledge base version, stored with every analysis |
| `conditions/` | One file per condition. Format and rules: [`conditions/README.md`](conditions/README.md). First drafts from Stage 3c (all `draft`, not yet reviewed) |
| `findings/` | One shared dictionary of symptoms, signs and reading patterns. **Exists:** [`findings/symptoms.yaml`](findings/symptoms.yaml), 20 draft symptoms focused on fever and infections |
| `findings/readings.yaml` | Findings worked out from readings (e.g. measured fever). First drafts from Stage 3c (all `draft`, not yet reviewed) |
| `sources/` | The source register [`sources/sources.yaml`](sources/sources.yaml): title, publisher, edition, year, link and **licence status**. A source can be used only once its licence is `permitted` |

Rules, enforced by the automatic checker (`engine/src/ironclad_engine/knowledge/base.py`):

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
