"""Clinical sign-off list (Stage 2d): every limit and rule the safety
layer uses, in one place, for a clinician to approve or change.

The list is BUILT FROM THE CODE: every number shown is read from the
same constants the rules use, so the list cannot fall out of step with
what the app really does. A test (test_signoff.py) fails if a limit is
added to the rules without being added here, or if
docs/CLINICAL_SIGNOFF.md is out of date.

Regenerate the document after any change:
    python -m ironclad_engine.safety.signoff --write
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import combinations as cmb
from . import news2 as n2
from . import rules as r
from ..ai import checks as ai
from ..differential import engine as df
from ..paths import ENGINE_DIR
from ..patient_view import guide as pv
from ..trends import changes as ch

DOC_PATH = ENGINE_DIR.parent / "docs" / "CLINICAL_SIGNOFF.md"

# How well-founded each item is today.
PUBLISHED = "Published source"
DRAFT = "Ironclad draft - no published number"
NOT_RECORDED = "Source not recorded - check against SA guidelines"

ORIGINAL_NOTE = ("From the original engine; no source was recorded. Check against "
                 "South African guidelines (e.g. Adult Primary Care, APC).")


@dataclass
class Item:
    id: str
    rule: str                 # what the rule checks, in plain words
    value: str                # the current number(s), read from the code
    result: str               # what happens: URGENT / PRIORITY / shown / ...
    source: str
    basis: str                # PUBLISHED / DRAFT / NOT_RECORDED
    refs: list[str] = field(default_factory=list)   # constants in the code

    def to_dict(self) -> dict:
        return {"id": self.id, "rule": self.rule, "value": self.value,
                "result": self.result, "source": self.source, "basis": self.basis,
                "refs": list(self.refs)}


@dataclass
class Section:
    title: str
    note: str
    items: list[Item]


def g(x: float) -> str:
    return f"{x:g}"


def bands(bands_: list[tuple[float, int]], above: int, step: float, unit: str = "") -> str:
    """NEWS2 bands as text, e.g. '8 or less: 3; 9-11: 1; ...; 25 or more: 3'."""
    parts, low = [], None
    for limit, points in bands_:
        if low is None:
            parts.append(f"{g(limit)}{unit} or less: {points}")
        else:
            parts.append(f"{g(low)}-{g(limit)}{unit}: {points}")
        low = round(limit + step, 1)
    parts.append(f"{g(low)}{unit} or more: {above}")
    return "; ".join(parts)


def sections() -> list[Section]:
    ref = lambda mod, *names: [f"{mod}.{n}" for n in names]  # noqa: E731
    R, N, C, T = "safety.rules", "safety.news2", "safety.combinations", "trends.changes"

    single = Section("A. Single readings (adults 18 and over)", ORIGINAL_NOTE, [
        Item("A1", "Very high blood pressure",
             f"top {r.SEVERE_SYSTOLIC} or more, or bottom {r.SEVERE_DIASTOLIC} or more",
             "URGENT if with a danger symptom (chest pain, trouble breathing, confusion, "
             "one-sided weakness, very bad headache, vision change, fits); otherwise "
             "PRIORITY with 'recheck after 5 minutes of rest'",
             "Not recorded", NOT_RECORDED,
             ref(R, "SEVERE_SYSTOLIC", "SEVERE_DIASTOLIC")),
        Item("A2", "Low blood pressure with symptoms",
             f"top under {r.LOW_SYSTOLIC} with dizziness, fainting or confusion",
             "URGENT", "Not recorded", NOT_RECORDED, ref(R, "LOW_SYSTOLIC")),
        Item("A3", "Low oxygen", f"under {r.LOW_OXYGEN}% (also for children)",
             "URGENT (note added if the patient has COPD)", "Not recorded", NOT_RECORDED,
             ref(R, "LOW_OXYGEN")),
        Item("A4", "Pulse too fast or too slow",
             f"over {r.HIGH_PULSE} or under {r.LOW_PULSE} beats/min",
             "URGENT", "Not recorded", NOT_RECORDED, ref(R, "HIGH_PULSE", "LOW_PULSE")),
        Item("A5", "Very high or low temperature",
             f"{g(r.HIGH_TEMP)} °C or more, or under {g(r.LOW_TEMP)} °C",
             "URGENT", "Not recorded", NOT_RECORDED, ref(R, "HIGH_TEMP", "LOW_TEMP")),
        Item("A6", "Fever with signs of sepsis",
             f"fever {g(r.FEVER)} °C or more with pulse over {r.SEPSIS_PULSE}, or top BP "
             f"under {r.SEPSIS_SYSTOLIC}, or confusion, or fast/deep breathing",
             "URGENT ('could be sepsis')", "Not recorded", NOT_RECORDED,
             ref(R, "FEVER", "SEPSIS_PULSE", "SEPSIS_SYSTOLIC")),
        Item("A7", "Low blood sugar", f"under {g(r.LOW_SUGAR)} mmol/L",
             "URGENT", "Not recorded", NOT_RECORDED, ref(R, "LOW_SUGAR")),
        Item("A8", "High blood sugar",
             f"over {g(r.HIGH_SUGAR)} mmol/L, or meter shows 'HI'",
             "URGENT with vomiting, stomach pain, fast/deep breathing, confusion or very "
             "drowsy; otherwise PRIORITY", "Not recorded", NOT_RECORDED,
             ref(R, "HIGH_SUGAR")),
        Item("A9", "Danger symptoms on their own",
             "chest pain, trouble breathing, fits, heavy bleeding, sudden weakness, "
             "trouble speaking, weakness on one side",
             "URGENT", "Not recorded", NOT_RECORDED),
    ])

    pregnancy = Section("B. Pregnancy", ORIGINAL_NOTE, [
        Item("B1", "Very high blood pressure in pregnancy",
             f"top {r.PREG_SEVERE_SYSTOLIC} or more, or bottom {r.PREG_SEVERE_DIASTOLIC} "
             "or more", "URGENT", "Not recorded", NOT_RECORDED,
             ref(R, "PREG_SEVERE_SYSTOLIC", "PREG_SEVERE_DIASTOLIC")),
        Item("B2", "Raised blood pressure in pregnancy",
             f"top {r.PREG_SYSTOLIC} or more, or bottom {r.PREG_DIASTOLIC} or more, at "
             f"{r.PREG_WEEKS} weeks or more (weeks unknown: treated as {r.PREG_WEEKS}+)",
             "URGENT with headache, vision change, pain under the right ribs or sudden "
             "swelling of face/hands ('could be pre-eclampsia'); otherwise PRIORITY",
             "Not recorded", NOT_RECORDED,
             ref(R, "PREG_SYSTOLIC", "PREG_DIASTOLIC", "PREG_WEEKS")),
    ])

    children = Section("C. Children", ORIGINAL_NOTE, [
        Item("C1", "Who counts as a child", "under 18 years (adult limits not used)",
             "Note: 'check against child ranges'", "Not recorded", NOT_RECORDED,
             ["models.patient.Patient.is_child"]),
        Item("C2", "Child danger signs",
             "cannot drink or breastfeed, vomits everything, fits, very drowsy, "
             "trouble breathing", "URGENT", "Not recorded", NOT_RECORDED),
    ])

    plausible = Section(
        "D. Readings treated as typing or measuring errors",
        "Readings outside these ranges are not used; the health worker is asked to "
        "measure again.",
        [Item(f"D{i}", f"Possible range: {label}", f"{g(low)} to {g(high)}",
              "Reading ignored; 'measure again'", "Not recorded", NOT_RECORDED,
              [f"{R}.PLAUSIBLE[{key}]"])
         for i, (key, (label, low, high)) in enumerate(r.PLAUSIBLE.items(), start=1)]
        + [Item(f"D{len(r.PLAUSIBLE) + 1}", "Blood pressure top and bottom",
                "bottom must be lower than top", "Both ignored; 'measure again'",
                "Not recorded", NOT_RECORDED)])

    news = Section(
        "E. NEWS2 early-warning score",
        "Points per measurement (0-3), added up. Adults 16+ who are not pregnant. "
        "SpO2 scale 1 only.",
        [
            Item("E1", "Breathing rate points",
                 bands(n2.RESP_RATE_BANDS, n2.RESP_RATE_ABOVE, 1, "/min"), "Points",
                 "RCP NEWS2 (2017)", PUBLISHED,
                 ref(N, "RESP_RATE_BANDS", "RESP_RATE_ABOVE")),
            Item("E2", "Oxygen points (SpO2 scale 1)",
                 bands(n2.SPO2_SCALE1_BANDS, n2.SPO2_SCALE1_ABOVE, 1, "%"), "Points",
                 "RCP NEWS2 (2017)", PUBLISHED,
                 ref(N, "SPO2_SCALE1_BANDS", "SPO2_SCALE1_ABOVE")),
            Item("E3", "Extra oxygen points",
                 f"yes: {n2.OXYGEN_POINTS[True]}; no (room air): {n2.OXYGEN_POINTS[False]}",
                 "Points", "RCP NEWS2 (2017)", PUBLISHED, ref(N, "OXYGEN_POINTS")),
            Item("E4", "Top blood pressure points",
                 bands(n2.SYSTOLIC_BANDS, n2.SYSTOLIC_ABOVE, 1), "Points",
                 "RCP NEWS2 (2017)", PUBLISHED, ref(N, "SYSTOLIC_BANDS", "SYSTOLIC_ABOVE")),
            Item("E5", "Pulse points", bands(n2.PULSE_BANDS, n2.PULSE_ABOVE, 1), "Points",
                 "RCP NEWS2 (2017)", PUBLISHED, ref(N, "PULSE_BANDS", "PULSE_ABOVE")),
            Item("E6", "Alertness points (ACVPU)",
                 "; ".join(f"{k}: {v}" for k, v in n2.ALERTNESS_POINTS.items()), "Points",
                 "RCP NEWS2 (2017)", PUBLISHED, ref(N, "ALERTNESS_POINTS")),
            Item("E7", "Temperature points",
                 bands(n2.TEMP_BANDS, n2.TEMP_ABOVE, 0.1, " °C"), "Points",
                 "RCP NEWS2 (2017)", PUBLISHED, ref(N, "TEMP_BANDS", "TEMP_ABOVE")),
            Item("E8", "Risk bands",
                 f"0-{n2.MEDIUM_TOTAL - 1} low; any single 3 low-medium; "
                 f"{n2.MEDIUM_TOTAL}-{n2.HIGH_TOTAL - 1} medium; {n2.HIGH_TOTAL}+ high",
                 "Risk shown with RCP response", "RCP NEWS2 (2017)", PUBLISHED,
                 ref(N, "MEDIUM_TOTAL", "HIGH_TOTAL")),
            Item("E9", "Who NEWS2 is used for",
                 f"age {n2.ADULT_AGE} or over (or age unknown, with a note); not in pregnancy",
                 "Otherwise a note names the right score", "RCP NEWS2 (2017)", PUBLISHED,
                 ref(N, "ADULT_AGE")),
            Item("E10", "How NEWS2 changes our warning level",
                 f"total {n2.MEDIUM_TOTAL} or more (medium or high); one measurement "
                 "scoring 3; incomplete scores count as 'at least'",
                 "URGENT for 5+; PRIORITY for a single 3", "Ironclad decision", DRAFT),
        ])

    patterns = Section(
        "F. Dangerous combinations (fever and infections)",
        "Each names what it could be, never a diagnosis. Children get F1 only.",
        [
            Item("F1", "Meningitis warning",
                 f"fever ({g(cmb.FEVER_C)} °C+ or reported) with stiff neck; or fever with "
                 "reduced alertness plus headache or rash",
                 "URGENT - could be bacterial meningitis or meningococcal disease",
                 cmb.SOURCES["meningitis"], PUBLISHED, ref(C, "FEVER_C")),
            Item("F2", "Sepsis warning (qSOFA)",
                 f"a sign of infection with 2 or more of: breathing {cmb.QSOFA_RESP_RATE}+/min, "
                 f"reduced alertness, top BP {cmb.QSOFA_SYSTOLIC} or lower",
                 "URGENT - could be sepsis, naming where it may have started",
                 cmb.SOURCES["qsofa"], PUBLISHED,
                 ref(C, "QSOFA_RESP_RATE", "QSOFA_SYSTOLIC")),
            Item("F3", "Signs that count as 'a sign of infection' for F2",
                 ", ".join(sorted(cmb.INFECTION_SIGNS)) + ", or fever measured",
                 "Used by F2", "Ironclad decision", DRAFT),
            Item("F4", "Pneumonia warning (CRB-65)",
                 f"cough or breathing symptoms with fever; 1 point each: confusion, "
                 f"breathing {cmb.CRB65_RESP_RATE}+/min, top BP under {cmb.CRB65_SYSTOLIC} "
                 f"or bottom {cmb.CRB65_DIASTOLIC} or lower, age {cmb.CRB65_AGE}+",
                 "3-4 URGENT; 1-2 PRIORITY; 0 ASSESS - could be community-acquired pneumonia",
                 cmb.SOURCES["crb65"], PUBLISHED,
                 ref(C, "CRB65_RESP_RATE", "CRB65_SYSTOLIC", "CRB65_DIASTOLIC", "CRB65_AGE")),
            Item("F5", "TB check",
                 "any of: cough, fever, night sweats, weight loss",
                 "TB TEST (test at this visit) - level not changed. Advisor: should it be "
                 "PRIORITY?", cmb.SOURCES["tb"], PUBLISHED),
        ])

    trends = Section(
        "G. Changes since earlier checks",
        f"Earlier checks from the last {ch.LOOKBACK_DAYS} days are used.",
        [
            Item("G1", "Oxygen falling",
                 f"down {ch.OXYGEN_DROP} points or more since the last check "
                 "(not compared if extra oxygen changed)",
                 "PRIORITY", ch.SOURCES["oxygen_drop"], PUBLISHED, ref(T, "OXYGEN_DROP")),
            Item("G2", "Early-warning score rising",
                 f"NEWS2 up {ch.NEWS2_RISE} points or more since the last complete score",
                 "PRIORITY", ch.SOURCES["news2_rise"], DRAFT, ref(T, "NEWS2_RISE")),
            Item("G3", "Weight falling",
                 f"more than {g(ch.WEIGHT_LOSS_PCT)}% within {ch.WEIGHT_DAYS} days "
                 "(compared with the highest weight)",
                 "Shown; counts as 'weight loss' for the TB check",
                 ch.SOURCES["weight_loss"], PUBLISHED,
                 ref(T, "WEIGHT_LOSS_PCT", "WEIGHT_DAYS")),
            Item("G4", "Fever repeating",
                 f"fever ({g(ch.FEVER_C)} °C+) at this check and the one(s) just before",
                 "Shown", ch.SOURCES["fever_repeat"], DRAFT, ref(T, "FEVER_C")),
            Item("G5", "How recent 'the last check' must be",
                 f"within {ch.RECENT_DAYS} days (G1, G2, G4); history kept for "
                 f"{ch.LOOKBACK_DAYS} days", "Older checks not compared",
                 "Ironclad decision", DRAFT, ref(T, "RECENT_DAYS", "LOOKBACK_DAYS")),
        ])

    words = Section(
        "H. Words the app recognises as symptoms",
        "Free text is matched to these signs; 'no ...', 'denies ...' are ignored. "
        "Written as search patterns: '(a /b )?' means 'a', 'b' or nothing; '?' after "
        "a letter or bracket means it is optional; '[- ]' means a dash or a space.",
        [Item(f"H{i}", f"Words for: {sign}", ", ".join(p.replace("\\b", "") for p in pats),
              "Used by the rules above", "Ironclad decision", DRAFT)
         for i, (sign, pats) in enumerate(r.SIGN_PATTERNS.items(), start=1)])

    D = "differential.engine"
    possible = Section(
        "I. Possible illnesses (Stage 4) - how they are ranked",
        "Health workers only; information, never changes the safety level. The facts "
        "come from the knowledge base (reviewed separately with the review pack). The "
        "points below are Ironclad's own and decide the ORDER only.",
        [
            Item("I1", "Points for a sign that fits",
                 f"strong {df.STRONG_POINTS}, moderate {df.MODERATE_POINTS}, "
                 f"weak {df.WEAK_POINTS}", "Adds to the illness's total",
                 "Ironclad decision", DRAFT,
                 ref(D, "STRONG_POINTS", "MODERATE_POINTS", "WEAK_POINTS")),
            Item("I2", "Points taken away when a 'points away' sign is present",
                 f"{df.AGAINST_POINTS}", "Lowers the total; shown under 'does not fit'",
                 "Ironclad decision", DRAFT, ref(D, "AGAINST_POINTS")),
            Item("I3", "Points taken away when a strong sign is answered No",
                 f"{df.ABSENT_STRONG_POINTS}", "Lowers the total; shown under 'does not fit'",
                 "Ironclad decision", DRAFT, ref(D, "ABSENT_STRONG_POINTS")),
            Item("I4", "When an illness is shown",
                 f"at least {df.MIN_FITTING_SIGNS} fitting sign(s)",
                 "Shown with every reason; illnesses with a danger sign present are "
                 "listed first; equal points -> the bigger share of the illness's signs "
                 "fitting goes first", "Ironclad decision", DRAFT, ref(D, "MIN_FITTING_SIGNS")),
        ])

    A = "ai.checks"
    aichecks = Section(
        "J. Checks on every AI answer (Stage 5)",
        "The AI answers in fixed boxes. A line that breaks a rule is removed before "
        "anyone sees it, and the screen says what was removed. The AI can never change "
        "the safety level or the list of possible illnesses.",
        [
            Item("J1", "Lines that lower urgency are removed",
                 "e.g. 'not urgent', 'can go home', 'no need to refer', 'looks fine', "
                 "'can wait'", "Removed and reported", "Ironclad decision", DRAFT),
            Item("J2", "Lines that sound like a diagnosis are removed",
                 "e.g. 'the patient has', 'diagnosis is', 'diagnosed with'",
                 "Removed and reported", "Ironclad decision", DRAFT),
            Item("J3", "Medicine advice is removed",
                 "doses (e.g. '500 mg', '5 ml'), how often to take, stopping or changing "
                 "medicines", "Removed and reported", "Ironclad decision", DRAFT),
            Item("J4", "Illnesses using an id that is not in the software's list are removed",
                 "the AI must use the list's exact ids, or an empty id for an illness "
                 "outside the Ironclad library (shown as 'not in the Ironclad library')",
                 "Removed and reported", "Ironclad decision", DRAFT),
            Item("J5", "Most items kept in each box",
                 f"top 3 most likely {ai.MAX_TOP}, all possibilities {ai.MAX_ALL}, "
                 f"questions {ai.MAX_QUESTIONS}, missing information "
                 f"{ai.MAX_MISSING}, extra warnings {ai.MAX_WARNINGS}; each line at most "
                 f"{ai.MAX_TEXT_CHARS} characters", "Extra items dropped and reported",
                 "Ironclad decision", DRAFT,
                 ref(A, "MAX_TOP", "MAX_ALL", "MAX_QUESTIONS", "MAX_MISSING",
                     "MAX_WARNINGS", "MAX_TEXT_CHARS")),
            Item("J6", "Danger signs left out of the AI's top 3",
                 "an illness in the software's list with a danger sign present that is "
                 "not in the AI's top 3",
                 "The software adds a reminder above the AI answer so it is not overlooked",
                 "Ironclad decision", DRAFT, ref(A, "DANGER_REMINDER")),
        ])

    P = "patient_view.guide"
    kitems = [
        Item("K1", "Where to go first, by danger level",
             "; ".join(f"{lv}: {pv.WHERE_TO_GO[lv]}" for lv in ("URGENT", "PRIORITY", "NONE")),
             "Shown to the patient; never calmer than the danger level",
             "Ironclad decision", DRAFT, ref(P, "WHERE_TO_GO")),
        Item("K2", "An illness with a danger sign present",
             "at least PRIORITY wording ('today')",
             "Shown to the patient under that illness", "Ironclad decision", DRAFT),
        Item("K3", "Children", f"under {pv.CHILD_AGE}: {pv.CHILD_SPECIALIST} named first",
             "Shown to the patient", "Ironclad decision", DRAFT,
             ref(P, "CHILD_AGE", "CHILD_SPECIALIST")),
    ]
    n = 4
    for cid, doc in sorted(pv.CONDITION_SPECIALISTS.items()):
        kitems.append(Item(f"K{n}", f"Specialist type for illness '{cid}'", doc,
                           "Shown to the patient", "Ironclad decision", DRAFT,
                           ref(P, "CONDITION_SPECIALISTS")))
        n += 1
    for key, doc in sorted(pv.PATTERN_SPECIALISTS.items()):
        kitems.append(Item(f"K{n}", f"Specialist type for danger combination '{key}'", doc,
                           "Shown to the patient", "Ironclad decision", DRAFT,
                           ref(P, "PATTERN_SPECIALISTS")))
        n += 1
    for key, note in sorted(pv.EXTRA_NOTES.items()):
        kitems.append(Item(f"K{n}", f"Extra note for '{key}'", note,
                           "Shown to the patient", "Ironclad decision", DRAFT,
                           ref(P, "EXTRA_NOTES")))
        n += 1
    patient_side = Section(
        "K. What patients see after a safety check (decision D34)",
        "Patients see the danger level, the danger combinations and what they can lead "
        "to, the ranked list of possible illnesses, and the TYPE of specialist doctor for "
        "each. Ironclad never names a real doctor. Always shown with 'this is not a "
        "diagnosis'.",
        kitems)

    return [single, pregnancy, children, plausible, news, patterns, trends, words, possible,
            aichecks, patient_side]


def all_items() -> list[Item]:
    return [i for s in sections() for i in s.items]


def to_dict() -> dict:
    return {
        "rules_version": r.RULES_VERSION,
        "sections": [{"title": s.title, "note": s.note,
                      "items": [i.to_dict() for i in s.items]} for s in sections()],
    }


def _cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def to_markdown() -> str:
    items = all_items()
    counts = {b: sum(1 for i in items if i.basis == b)
              for b in (PUBLISHED, DRAFT, NOT_RECORDED)}
    out = [
        "# Ironclad Health - clinical sign-off list",
        "",
        "<!-- GENERATED FILE: do not edit by hand. Regenerate with:",
        "     python -m ironclad_engine.safety.signoff --write -->",
        "",
        f"**Rules version:** `{r.RULES_VERSION}`  ",
        f"**Items:** {len(items)} - {counts[PUBLISHED]} from a published source, "
        f"{counts[DRAFT]} Ironclad drafts, {counts[NOT_RECORDED]} with no source recorded.",
        "",
        "Every limit and rule the safety layer uses, read directly from the code. "
        "Nothing here is approved yet. For each item the clinical advisor ticks "
        "**Approve**, or writes the **change** and the reason. Approved changes are "
        "made in the code, `RULES_VERSION` is raised, and the decision is recorded "
        "in `docs/DECISIONS.md` (see `docs/SAFETY.md`).",
        "",
        "Basis: **Published source** = taken from the named guideline (check it applies "
        "in South Africa). **Ironclad draft** = our own choice, no published number. "
        "**Source not recorded** = from the original engine; check first.",
        "",
    ]
    for s in sections():
        out += [f"## {s.title}", "", s.note, "",
                "| ID | Rule | Current value | Result | Source | Basis | Advisor decision |",
                "|---|---|---|---|---|---|---|"]
        for i in s.items:
            out.append(f"| {i.id} | {_cell(i.rule)} | {_cell(i.value)} | {_cell(i.result)} "
                       f"| {_cell(i.source)} | {i.basis} | [ ] Approve  [ ] Change: |")
        out.append("")
    out += [
        "## Sign-off",
        "",
        "| | |",
        "|---|---|",
        "| Clinical advisor name | |",
        "| Registration (HPCSA / SANC) number | |",
        "| Signature | |",
        "| Date | |",
        "",
    ]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clinical sign-off list")
    parser.add_argument("--write", action="store_true",
                        help=f"write {DOC_PATH.relative_to(ENGINE_DIR.parent)}")
    args = parser.parse_args(argv)
    text = to_markdown()
    if args.write:
        DOC_PATH.write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {DOC_PATH}")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
