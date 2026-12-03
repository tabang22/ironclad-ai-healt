"""Dangerous combinations (Stage 2b): signs that are worrying TOGETHER.

First clinical area: fever and infections. Each pattern comes from a
published clinical tool, named in its `source`, and states clearly:
  - which infection(s) it may point to ("related infections"),
  - how urgent it is ("urgency"), and
  - what to do ("action").
Nothing here confirms a diagnosis: a pattern means "this could be X,
act now", never "this is X".

!!! A DOCTOR MUST CHECK EVERY PATTERN, NAME AND NUMBER HERE BEFORE REAL USE. !!!

Patterns:
  1. Meningitis warning    fever + stiff neck, or fever + reduced
                           alertness + headache or rash          -> URGENT
  2. Sepsis warning (qSOFA) with a sign of infection, 2 or more of:
                           breathing 22+, reduced alertness,
                           systolic BP 100 or lower              -> URGENT
  3. Pneumonia severity (CRB-65) with cough/breathing symptoms + fever:
                           confusion, breathing 30+, low BP,
                           age 65+. 3-4 -> URGENT, 1-2 -> PRIORITY,
                           0 -> ASSESS
  4. TB check              cough, fever, night sweats, weight loss
                           -> TB TEST (test at this visit; does not
                           change the warning level on its own)
Children (under 18) get pattern 1 only (WHO IMCI: fever with stiff neck
is "very severe febrile disease"); the adult scores are not used.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# [CHECK] Limits.
FEVER_C = 38.0                 # same as rules.FEVER
QSOFA_RESP_RATE = 22           # Sepsis-3: respiratory rate >= 22/min
QSOFA_SYSTOLIC = 100           # Sepsis-3: systolic BP <= 100 mmHg
CRB65_RESP_RATE = 30           # CURB-65 / CRB-65: respiratory rate >= 30/min
CRB65_SYSTOLIC = 90            # systolic BP < 90 ...
CRB65_DIASTOLIC = 60           # ... or diastolic BP <= 60
CRB65_AGE = 65

SOURCES = {
    "meningitis": "NICE NG240 (2024) Meningitis (bacterial) and meningococcal disease; "
                  "WHO IMCI chart booklet (2014) for children",
    "qsofa": "Singer M et al. Sepsis-3 definitions, JAMA 2016;315(8):801-810 (qSOFA)",
    "crb65": "Lim WS et al. Thorax 2003;58:377-382 (CURB-65/CRB-65); "
             "British Thoracic Society CAP guideline 2009",
    "tb": "WHO consolidated guidelines on tuberculosis, Module 2: screening (2021); "
          "South African National TB guidelines - symptom screen",
}

# What each urgency means, in words a health worker can act on. [CHECK]
URGENCY_TEXT = {
    "URGENT": "URGENT - see this patient now; think about sending to hospital.",
    "PRIORITY": "PRIORITY - a doctor should see this patient today.",
    "TB TEST": "TB TEST - test for TB at this visit (not an emergency on its own).",
    "ASSESS": "ASSESS - no emergency signs on this score; a clinician should still assess.",
}

# [CHECK] Related infections, as named by each source.
MENINGITIS_INFECTIONS = ["bacterial meningitis", "meningococcal disease"]
PNEUMONIA_INFECTIONS = ["community-acquired pneumonia (lung infection)"]
TB_INFECTIONS = ["tuberculosis (TB) of the lungs"]

# Sepsis is the body's dangerous reaction to an infection. The sign of
# infection found tells where it may have started. [CHECK]
SEPSIS_SOURCES = {
    "painful urination": "urine infection (UTI / kidney infection)",
    "cough": "chest infection (pneumonia)",
    "stiff neck": "meningitis",
}
SEPSIS_UNKNOWN_SOURCE = "infection - source not yet known"

# Signs (from rules.detect_signs) that suggest an infection. [CHECK]
INFECTION_SIGNS = {"fever", "chills", "cough", "painful urination", "stiff neck"}
ALTERED = {"confusion", "very drowsy"}


@dataclass
class Pattern:
    key: str
    name: str
    level: Optional[str]            # "URGENT", "PRIORITY" or None (does not change the level)
    urgency: str                    # key of URGENCY_TEXT
    infections: list[str]           # related infections ("could be")
    found: list[str]                # what was found that triggered it
    action: str                     # what to do
    missing: list[str] = field(default_factory=list)
    score: Optional[int] = None

    @property
    def urgency_text(self) -> str:
        return URGENCY_TEXT[self.urgency]

    def reason(self) -> str:
        return (f"{self.name} - could be {' or '.join(self.infections)}. "
                f"Found: {', '.join(self.found)}. {self.action}")

    def to_dict(self) -> dict:
        return {
            "key": self.key, "name": self.name, "level": self.level,
            "urgency": self.urgency, "urgency_text": self.urgency_text,
            "infections": list(self.infections),
            "found": list(self.found), "action": self.action,
            "missing": list(self.missing), "score": self.score,
            "source": SOURCES[self.key],
        }


def _fever(signs: set[str], temp: Optional[float]) -> Optional[str]:
    if temp is not None and temp >= FEVER_C:
        return f"temperature {temp:g} °C"
    if "fever" in signs:
        return "fever reported"
    return None


def _altered(signs: set[str], consciousness: Optional[str]) -> Optional[str]:
    if consciousness and consciousness != "alert":
        return f"alertness: {consciousness}"
    hit = sorted(signs & ALTERED)
    return hit[0] if hit else None


def _meningitis(signs, fever, altered) -> Optional[Pattern]:
    if not fever:
        return None
    if "stiff neck" in signs:
        found = [fever, "stiff neck"]
    elif altered and (signs & {"headache", "very bad headache", "rash"}):
        found = [fever, altered, *sorted(signs & {"headache", "very bad headache", "rash"})]
    else:
        return None
    infections = list(MENINGITIS_INFECTIONS)
    action = "Treat as an emergency: urgent hospital assessment."
    if "rash" in signs:
        action += " Fever with a rash can be meningococcal infection - do not wait."
    return Pattern("meningitis", "Meningitis warning", "URGENT", "URGENT",
                   infections, found, action)


def _sepsis(signs, fever, altered, consciousness, resp_rate, sbp) -> Optional[Pattern]:
    infection = sorted(signs & INFECTION_SIGNS)
    if fever and "fever" not in infection:
        infection.insert(0, fever)  # fever measured, not reported
    if not infection:
        return None
    found, missing = [], []
    if resp_rate is None:
        missing.append("breathing rate")
    elif resp_rate >= QSOFA_RESP_RATE:
        found.append(f"breathing rate {resp_rate:g}")
    if altered:
        found.append(altered)
    elif consciousness is None:
        missing.append("alertness")
    if sbp is None:
        missing.append("systolic blood pressure")
    elif sbp <= QSOFA_SYSTOLIC:
        found.append(f"systolic BP {sbp:g}")
    if len(found) < 2:
        return None
    sources = [SEPSIS_SOURCES[s] for s in sorted(signs) if s in SEPSIS_SOURCES]
    infections = ["sepsis (infection affecting the whole body)"]
    infections.append("starting from " + (" or ".join(sources) if sources
                                          else SEPSIS_UNKNOWN_SOURCE))
    return Pattern(
        "qsofa", f"Sepsis warning (qSOFA {len(found)} of 3)", "URGENT", "URGENT",
        [" ".join(infections)],
        [*found, "signs of infection: " + ", ".join(infection)],
        "High risk of a bad outcome: urgent assessment for sepsis.",
        missing=missing, score=len(found))


def _pneumonia(signs, fever, altered, consciousness, resp_rate, sbp, dbp, age) -> Optional[Pattern]:
    chest = sorted(signs & {"cough", "trouble breathing", "coughing blood"})
    if not (chest and fever):
        return None
    found, missing = [], []
    if altered:
        found.append(altered)
    elif consciousness is None:
        missing.append("alertness")
    if resp_rate is None:
        missing.append("breathing rate")
    elif resp_rate >= CRB65_RESP_RATE:
        found.append(f"breathing rate {resp_rate:g}")
    if sbp is None and dbp is None:
        missing.append("blood pressure")
    elif (sbp is not None and sbp < CRB65_SYSTOLIC) or (
            dbp is not None and dbp <= CRB65_DIASTOLIC):
        found.append("low blood pressure")
    if age is None:
        missing.append("age")
    elif age >= CRB65_AGE:
        found.append(f"age {age:g}")
    score = len(found)
    name = f"Pneumonia warning (CRB-65 {'at least ' if missing else ''}{score} of 4)"
    basis = [*chest, fever, *found]
    if score >= 3:
        level, urgency, action = "URGENT", "URGENT", "Severe: urgent hospital admission."
    elif score >= 1:
        level, urgency, action = ("PRIORITY", "PRIORITY",
                                  "Consider sending to hospital; a doctor should see the "
                                  "patient today.")
    else:
        level, urgency = None, "ASSESS"
        action = ("Score is incomplete - measure the missing readings." if missing else
                  "Low severity score; a clinician should still assess for pneumonia.")
    return Pattern("crb65", name, level, urgency, list(PNEUMONIA_INFECTIONS), basis,
                   action, missing=missing, score=score)


def _tb_check(signs, fever) -> Optional[Pattern]:
    found = []
    if "cough" in signs or "coughing blood" in signs:
        found.append("cough")
    if fever:
        found.append("fever")
    found += sorted(signs & {"night sweats", "weight loss"})
    if not found:
        return None
    action = ("TB check: collect a sputum sample and test for TB at this visit, "
              "as national TB guidelines advise.")
    return Pattern("tb", f"TB check needed ({len(found)} of 4 TB symptoms)", None,
                   "TB TEST", list(TB_INFECTIONS), found, action, score=len(found))


def find_patterns(
    *,
    signs: set[str],
    is_child: bool,
    age: Optional[float],
    temp: Optional[float],
    resp_rate: Optional[float],
    sbp: Optional[float],
    dbp: Optional[float],
    consciousness: Optional[str],
) -> list[Pattern]:
    """Return every dangerous combination found, most urgent first.
    Readings must already be sanity-checked (impossible values removed)."""
    fever = _fever(signs, temp)
    altered = _altered(signs, consciousness)
    found = [_meningitis(signs, fever, altered)]
    if not is_child:  # adult scores do not apply to children
        found += [
            _sepsis(signs, fever, altered, consciousness, resp_rate, sbp),
            _pneumonia(signs, fever, altered, consciousness, resp_rate, sbp, dbp, age),
            _tb_check(signs, fever),
        ]
    order = {"URGENT": 0, "PRIORITY": 1, "TB TEST": 2, "ASSESS": 3}
    return sorted((p for p in found if p), key=lambda p: order[p.urgency])
