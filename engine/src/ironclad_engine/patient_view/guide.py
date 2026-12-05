"""The patient's "Safety check" result (decision D34, December 2026).

Since D34 a patient sees, in plain words:
  1. the danger level (unchanged, from the safety rules);
  2. each danger combination found, what it COULD lead to, and what to do;
  3. the full ranked list of possible illnesses (the same list health
     workers see, from the knowledge base - no AI);
  4. for each, the TYPE of specialist doctor who deals with it and where
     to go first. Ironclad never names a real doctor.

Nothing here is a diagnosis. Nothing here can lower the danger level:
the "where to go" advice is never calmer than the level.

!!! The specialist types and wording are an IRONCLAD DRAFT. They are on
the clinical sign-off list (section K) and must be approved by a
clinician before real use. !!!
"""
from __future__ import annotations

from typing import Any, Optional

from ..differential.engine import Differential, Possibility
from ..safety.combinations import Pattern
from ..safety.rules import Assessment

CHILD_AGE = 18

# [CHECK] Type of specialist for each illness in the knowledge base.
CONDITION_SPECIALISTS: dict[str, str] = {
    "pneumonia-adult": "chest (lung) specialist - a pulmonologist",
    "pulmonary-tb-adult": "chest (lung) specialist - a pulmonologist",
    "meningitis-acute": "brain and nerve specialist (neurologist) or infection specialist",
    "urinary-tract-infection": "urine and bladder specialist - a urologist",
    "malaria": "infection specialist - an infectious diseases physician",
    "typhoid-fever": "infection specialist - an infectious diseases physician",
    "tick-bite-fever": "infection specialist - an infectious diseases physician",
    "tonsillitis-pharyngitis": "ear, nose and throat specialist - an ENT specialist",
}
# [CHECK] Type of specialist for each danger combination (safety/combinations.py).
PATTERN_SPECIALISTS: dict[str, str] = {
    "meningitis": "hospital emergency doctor first; later a brain and nerve specialist "
                  "(neurologist) or infection specialist",
    "qsofa": "hospital emergency doctor first; later an infection specialist or "
             "intensive care doctor",
    "crb65": "chest (lung) specialist - a pulmonologist",
    "tb": "chest (lung) specialist - a pulmonologist",
}
# [CHECK] Extra plain-language notes.
EXTRA_NOTES: dict[str, str] = {
    "pulmonary-tb-adult": "Public clinics test for TB.",
    "tb": "Public clinics test for TB.",
}
CHILD_SPECIALIST = "children's doctor - a paediatrician"
UNKNOWN_SPECIALIST = "your clinic or GP will decide if you need a specialist"

# [CHECK] Where to go first, by how urgent it is. Never calmer than the level.
WHERE_TO_GO = {
    "URGENT": ("Do not wait for an appointment. Go to the nearest hospital emergency "
               "unit now, or call 10177 for an ambulance (112 from a mobile phone)."),
    "PRIORITY": ("See a nurse or doctor at your clinic, or a GP (family doctor), TODAY. "
                 "They can refer you to the specialist if needed."),
    "NONE": ("If you are worried or it does not get better, visit your clinic or a GP "
             "(family doctor). They can refer you to the specialist if needed."),
}
PATTERN_DO_NOW = {
    "tb": "Ask your clinic for a TB test.",
}

NOT_A_DIAGNOSIS = ("These are POSSIBLE illnesses that can cause signs like yours. "
                   "This is not a diagnosis: only a nurse or doctor who examines you "
                   "can tell what you have. The list is DRAFT knowledge that a doctor "
                   "has not yet reviewed.")
PATTERNS_NOTE = ("Some signs are dangerous together. This shows what such a "
                 "combination CAN lead to - it does not mean you have it.")

_ORDER = {"URGENT": 0, "PRIORITY": 1, "NONE": 2}


def _stricter(*levels: Optional[str]) -> str:
    present = [lv for lv in levels if lv in _ORDER]
    return min(present, key=_ORDER.get) if present else "NONE"


def _doctor(specialist: str, is_child: bool) -> str:
    if is_child:
        return f"{CHILD_SPECIALIST} (for children); adult specialist: {specialist}"
    return specialist


def _pattern_view(p: Pattern, overall: str, is_child: bool) -> dict[str, Any]:
    level = _stricter(overall, p.level)
    do_now = PATTERN_DO_NOW.get(p.key) if level == "NONE" else None
    return {
        "key": p.key,
        "name": p.name,
        "can_lead_to": list(p.infections),
        "found": list(p.found),
        "level": level,
        "what_to_do": do_now or WHERE_TO_GO[level],
        "doctor": _doctor(PATTERN_SPECIALISTS.get(p.key, UNKNOWN_SPECIALIST), is_child),
        "note": EXTRA_NOTES.get(p.key, ""),
    }


def _possibility_view(p: Possibility, rank: int, overall: str,
                      is_child: bool) -> dict[str, Any]:
    # A danger sign from the guideline means "today" at the least.
    level = _stricter(overall, "PRIORITY" if p.danger_signs else None)
    return {
        "rank": rank,
        "id": p.id,
        "name": p.name,
        "must_not_miss": p.must_not_miss,
        "fits": [e.text for e in p.fits],
        "does_not_fit": [e.text for e in p.does_not_fit],
        "danger_signs": [e.text for e in p.danger_signs],
        "signs_total": p.signs_total,
        "level": level,
        "where_to_go": WHERE_TO_GO[level],
        "doctor": _doctor(CONDITION_SPECIALISTS.get(p.id, UNKNOWN_SPECIALIST), is_child),
        "note": EXTRA_NOTES.get(p.id, ""),
    }


def patient_guide(assessment: Assessment, differential: Optional[Differential],
                  age: Optional[float]) -> dict[str, Any]:
    """Everything the patient's result screen shows below the danger level."""
    overall = assessment.level or "NONE"
    is_child = age is not None and age < CHILD_AGE
    out: dict[str, Any] = {
        "patterns_note": PATTERNS_NOTE,
        "patterns": [_pattern_view(p, overall, is_child) for p in assessment.patterns],
        "note": NOT_A_DIAGNOSIS,
        "possibilities": [],
        "error": None,
        "kb_version": differential.kb_version if differential else None,
        "where_to_go": WHERE_TO_GO[overall],
    }
    if differential is None or differential.error:
        out["error"] = "The list of possible illnesses is not available right now."
        return out
    out["possibilities"] = [_possibility_view(p, i, overall, is_child)
                            for i, p in enumerate(differential.possibilities, start=1)]
    return out
