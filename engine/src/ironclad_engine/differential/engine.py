"""Stage 4a - possible illnesses ("differential"), worked out WITHOUT AI.

For each illness in the knowledge base, the engine looks at the
patient's answers (symptom Yes / No / not asked) and readings, and lists:

  * signs that FIT (present findings),
  * signs that DO NOT FIT (a "points away" finding present, or a strong
    finding answered No),
  * DANGER signs present (the illness's red flags),
  * what is still UNKNOWN (questions to ask, readings to measure),
  * risk factors to ask about and the tests the guideline recommends.

Every reason carries its source and page. Illnesses are ranked by a
simple, visible points total. This is information for HEALTH WORKERS
(and, since D34, patients in plain words). It never changes the safety
level, and it is not a diagnosis.

!!! The points below are an IRONCLAD DRAFT. They are on the clinical
sign-off list (section I) and must be approved by a clinician. !!!
"""
from __future__ import annotations

import operator
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from ..intake.catalogue import Catalogue, default_catalogue
from ..knowledge.base import Condition, KnowledgeBase, KnowledgeError, default_knowledge_base
from ..models.patient import Patient
from ..safety.rules import PLAUSIBLE

# ---------------------------------------------------------------- points (DRAFT)
STRONG_POINTS = 3      # a strong finding is present
MODERATE_POINTS = 2    # a moderate finding is present
WEAK_POINTS = 1        # a weak finding is present
AGAINST_POINTS = 2     # taken away: a "points away" finding is present
ABSENT_STRONG_POINTS = 1  # taken away: a strong finding was answered "No"
MIN_FITTING_SIGNS = 1  # an illness is shown only if at least this many signs fit

POINTS = {"strong": STRONG_POINTS, "moderate": MODERATE_POINTS, "weak": WEAK_POINTS}
STRENGTH_ORDER = {"strong": 0, "moderate": 1, "weak": 2, "against": 3}

OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt,
       "==": operator.eq, "!=": operator.ne}

DRAFT_NOTE = ("DRAFT knowledge, not yet reviewed by a clinician. These are possible "
              "illnesses to consider, not a diagnosis. The health worker decides.")

# Free text: "fever, cough and no rash" -> phrases; "no ..." means absent.
_SPLIT = re.compile(r"[,;.\n]|\band\b|\bwith\b|\bplus\b", re.IGNORECASE)
_NEGATION = re.compile(r"^(no|not|denies|without)\s+", re.IGNORECASE)


@dataclass
class Evidence:
    text: str
    where: str
    source: str
    strength: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "where": self.where, "source": self.source,
                "strength": self.strength, "note": self.note}


@dataclass
class Possibility:
    id: str
    name: str
    icd10: Optional[str]
    must_not_miss: bool
    status: str
    score: int
    fits: list[Evidence] = field(default_factory=list)
    does_not_fit: list[Evidence] = field(default_factory=list)
    danger_signs: list[Evidence] = field(default_factory=list)
    ask_about: list[str] = field(default_factory=list)
    measure: list[str] = field(default_factory=list)
    risk_factors: list[Evidence] = field(default_factory=list)
    tests: list[Evidence] = field(default_factory=list)
    signs_total: int = 0

    @property
    def share_fitting(self) -> float:
        """Share of this illness's listed signs that fit (0 to 1)."""
        return len(self.fits) / self.signs_total if self.signs_total else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "icd10": self.icd10,
                "must_not_miss": self.must_not_miss, "status": self.status,
                "score": self.score, "signs_total": self.signs_total,
                "fits": [e.to_dict() for e in self.fits],
                "does_not_fit": [e.to_dict() for e in self.does_not_fit],
                "danger_signs": [e.to_dict() for e in self.danger_signs],
                "ask_about": list(self.ask_about), "measure": list(self.measure),
                "risk_factors": [e.to_dict() for e in self.risk_factors],
                "tests": [e.to_dict() for e in self.tests]}


@dataclass
class Differential:
    kb_version: str
    possibilities: list[Possibility] = field(default_factory=list)
    not_considered: list[str] = field(default_factory=list)
    answered_yes: int = 0
    answered_no: int = 0
    error: Optional[str] = None
    note: str = DRAFT_NOTE

    def to_text(self) -> str:
        """The list as plain text, for the AI (Stage 5)."""
        lines = ["POSSIBLE ILLNESSES (clinic software, from the Standard Treatment "
                 "Guidelines; draft, not a diagnosis)"]
        if self.error:
            return "\n".join(lines + ["Not available: " + self.error])
        if not self.possibilities:
            lines.append("No illness in the knowledge base matches the information given.")
        for i, x in enumerate(self.possibilities, start=1):
            lines.append(f"{i}. id={x.id} | {x.name}" + (" | MUST NOT MISS" if x.must_not_miss else ""))
            lines.append("   Fits: " + (", ".join(e.text for e in x.fits) or "-"))
            if x.does_not_fit:
                lines.append("   Does not fit: " + ", ".join(e.text for e in x.does_not_fit))
            if x.danger_signs:
                lines.append("   DANGER SIGNS present: " + ", ".join(e.text for e in x.danger_signs))
            if x.ask_about:
                lines.append("   Not asked yet: " + ", ".join(x.ask_about))
            if x.measure:
                lines.append("   Not measured yet: " + ", ".join(x.measure))
        if self.not_considered:
            lines.append("Not considered: " + "; ".join(self.not_considered))
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {"kb_version": self.kb_version, "note": self.note, "error": self.error,
                "answered_yes": self.answered_yes, "answered_no": self.answered_no,
                "possibilities": [p.to_dict() for p in self.possibilities],
                "not_considered": list(self.not_considered)}


# ------------------------------------------------------------------ inputs

def symptom_answers(p: Patient, catalogue: Optional[Catalogue] = None) -> dict[str, bool]:
    """Symptom id -> True (yes) / False (no). Not asked = not in the dict.

    Structured answers come first. Typed text is used only for whole
    phrases that exactly match the symptom list ("fever, no rash").
    A "yes" always wins over a "no" for the same symptom (safer).
    """
    catalogue = catalogue or default_catalogue()
    answers: dict[str, bool] = {}

    def put(code: str, present: bool) -> None:
        answers[code] = answers.get(code, False) or present

    for s in p.structured_symptoms:
        if s.code:
            put(s.code, s.present)
    for phrase in _SPLIT.split(p.symptoms or ""):
        phrase = phrase.strip()
        if not phrase:
            continue
        negated = bool(_NEGATION.match(phrase))
        match = catalogue.lookup(_NEGATION.sub("", phrase))
        if match is not None and match.id not in {s.code for s in p.structured_symptoms}:
            put(match.id, not negated)
    return answers


def clean_readings(p: Patient) -> dict[str, Optional[float]]:
    """Readings that are possible (same ranges as the safety rules)."""
    values: dict[str, Optional[float]] = {}
    for key, (_label, low, high) in PLAUSIBLE.items():
        v = getattr(p.readings, key, None)
        values[key] = v if v is not None and low <= v <= high else None
    sbp, dbp = values.get("bp_systolic"), values.get("bp_diastolic")
    if sbp is not None and dbp is not None and dbp >= sbp:
        values["bp_systolic"] = values["bp_diastolic"] = None
    return values


# ------------------------------------------------------------------ matching

def _state(finding_id: str, kb: KnowledgeBase, answers: dict[str, bool],
           readings: dict[str, Optional[float]]) -> tuple[Optional[bool], str]:
    """(True / False / None = unknown, text describing it)."""
    name = kb.finding_names.get(finding_id, finding_id)
    rule = next((r for r in kb.readings if r["id"] == finding_id), None)
    if rule is None:
        if finding_id not in answers:
            return None, name
        return answers[finding_id], name
    value = readings.get(rule["measurement"])
    if value is None:  # not measured: say WHAT to measure
        return None, _measure_label(rule["measurement"])
    met = OPS[rule["operator"]](value, rule["value"])
    return met, f"{name} (measured {value:g})"


def _measure_label(measurement: str) -> str:
    if measurement.startswith("bp_"):
        return "Blood pressure"
    return PLAUSIBLE.get(measurement, (measurement.replace("_", " ").capitalize(),))[0]


def _applies(c: Condition, p: Patient) -> bool:
    if c.age_group == "adults":
        return p.age is None or not p.is_child
    if c.age_group == "children":
        return p.age is None or p.is_child
    return True


def _evidence(item: dict, text: str) -> Evidence:
    return Evidence(text=text, where=item["where"], source=item["source"],
                    strength=item.get("strength", ""), note=item.get("note", ""))


def consider(c: Condition, kb: KnowledgeBase, answers: dict[str, bool],
             readings: dict[str, Optional[float]]) -> Possibility:
    """Match one illness against the patient."""
    poss = Possibility(c.id, c.name, c.icd10, c.must_not_miss, c.status, 0,
                       signs_total=sum(1 for f in c.findings if f["strength"] != "against"))
    unknown: list[tuple[int, str, bool]] = []   # (order, name, is_reading)
    reading_ids = {r["id"] for r in kb.readings}

    for f in c.findings:
        state, text = _state(f["finding"], kb, answers, readings)
        strength = f["strength"]
        if state is None:
            unknown.append((STRENGTH_ORDER[strength], text, f["finding"] in reading_ids))
        elif strength == "against":
            if state:
                poss.score -= AGAINST_POINTS
                poss.does_not_fit.append(_evidence(f, f"{text}: present (points away)"))
        elif state:
            poss.score += POINTS[strength]
            poss.fits.append(_evidence(f, text))
        elif strength == "strong":
            poss.score -= ABSENT_STRONG_POINTS
            poss.does_not_fit.append(_evidence(f, f"{text}: answered No"))

    for rf in c.red_flags:
        state, text = _state(rf["finding"], kb, answers, readings)
        if state:
            poss.danger_signs.append(_evidence(rf, text))
        elif state is None and rf["finding"] in reading_ids:
            unknown.append((0, text, True))

    seen: set[str] = set()
    for _order, text, is_reading in sorted(unknown):
        if text in seen:
            continue
        seen.add(text)
        (poss.measure if is_reading else poss.ask_about).append(text)
    poss.risk_factors = [_evidence(x, x["factor"]) for x in c.risk_factors]
    poss.tests = [_evidence(x, x["test"]) for x in c.investigations]
    return poss


def find_possibilities(p: Patient, kb: Optional[KnowledgeBase] = None,
                       catalogue: Optional[Catalogue] = None) -> Differential:
    """Rank the illnesses in the knowledge base for this patient."""
    try:
        kb = kb or default_knowledge_base()
    except KnowledgeError as exc:
        return Differential("", error=f"The knowledge base could not be loaded: {exc}")
    answers = symptom_answers(p, catalogue)
    readings = clean_readings(p)
    d = Differential(kb.version, answered_yes=sum(answers.values()),
                     answered_no=sum(1 for v in answers.values() if not v))
    for c in kb.conditions:
        if not _applies(c, p):
            d.not_considered.append(f"{c.name}: written for {c.age_group} only")
            continue
        poss = consider(c, kb, answers, readings)
        if len(poss.fits) >= MIN_FITTING_SIGNS:
            d.possibilities.append(poss)
    # Danger signs first, then most points; equal points -> the illness with
    # the bigger SHARE of its signs fitting (a closer match), then
    # must-not-miss, then name.
    d.possibilities.sort(key=lambda x: (not x.danger_signs, -x.score, -x.share_fitting,
                                        not x.must_not_miss, x.name))
    return d
