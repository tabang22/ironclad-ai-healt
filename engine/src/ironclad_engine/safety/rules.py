"""Fixed-rule danger checks. These run on this computer, before and
independently of the AI, so a warning never depends on the AI.

!!! A DOCTOR MUST CHECK EVERY NUMBER IN THIS FILE BEFORE REAL USE. !!!
Keep these limits the same as prompts/system_prompt.md.

Symptom matching is simple keyword matching on the nurse's free text.
It is a safety net, not a full reader: it can miss signs written in
unusual words, so the AI and the nurse must still look for them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from ..models.patient import Patient
from . import news2 as news2_score
from .combinations import Pattern, find_patterns
from ..trends.changes import Change, earlier_checks, find_changes

# Increase when any limit or rule changes. Stored with every saved
# assessment (see docs/SAFETY.md).
RULES_VERSION = "2026.12-draft5"  # draft5: changes since earlier checks (trends/changes.py)

URGENT_BANNER ="URGENT: See this patient now. Think about sending to hospital."
PRIORITY_BANNER = "PRIORITY: The doctor should see this patient today."
CHILD_NOTE = (
    "Adult limits do not apply. The doctor must check this child's "
    "readings against child ranges."
)

# ------------------------------------------------------------ limits
# [CHECK] Adult limits.
SEVERE_SYSTOLIC = 180
SEVERE_DIASTOLIC = 120
LOW_SYSTOLIC = 90
LOW_OXYGEN = 92
HIGH_PULSE = 130
LOW_PULSE = 40
HIGH_TEMP = 39.0
LOW_TEMP = 35.0
FEVER = 38.0
SEPSIS_PULSE = 100
SEPSIS_SYSTOLIC = 100
LOW_SUGAR = 4.0
HIGH_SUGAR = 14.0
# [CHECK] Pregnancy limits.
PREG_SEVERE_SYSTOLIC = 160
PREG_SEVERE_DIASTOLIC = 110
PREG_SYSTOLIC = 140
PREG_DIASTOLIC = 90
PREG_WEEKS = 20

# [CHECK] Readings outside these ranges are treated as measuring or
# typing errors: the nurse is asked to recheck, and the value is not used.
PLAUSIBLE = {
    "bp_systolic": ("Systolic blood pressure", 50, 300),
    "bp_diastolic": ("Diastolic blood pressure", 20, 200),
    "pulse": ("Pulse", 20, 250),
    "temperature_c": ("Temperature", 30, 44),
    "blood_sugar_mmol": ("Blood sugar", 0.5, 40),
    "oxygen_pct": ("Oxygen", 50, 100),
    "respiratory_rate": ("Breathing rate", 2, 80),
    "weight_kg": ("Weight", 0.5, 350),
}

# ------------------------------------------------------------ symptoms
# Each sign -> regexes matched against lower-case symptom text.
SIGN_PATTERNS: dict[str, list[str]] = {
    "chest pain": [r"chest pain", r"pain in (the |his |her )?chest", r"chest tight"],
    "trouble breathing": [
        r"trouble breathing", r"difficult(y)? breathing", r"short(ness)? of breath",
        r"can'?t breathe", r"cannot breathe", r"breathless", r"struggling to breathe",
    ],
    "fast or deep breathing": [
        r"fast breathing", r"breathing fast", r"rapid breathing", r"deep breathing",
        r"breathing deep",
    ],
    "confusion": [r"confus", r"disorient", r"not making sense"],
    "weakness on one side": [
        r"weak(ness)? on one side", r"one[- ]sided weakness", r"face droop",
        r"facial droop", r"drooping face",
    ],
    "sudden weakness": [r"sudden(ly)? weak", r"collapse"],
    "trouble speaking": [
        r"slurred", r"trouble speaking", r"difficult(y)? speaking",
        r"can'?t speak", r"cannot speak",
    ],
    "very bad headache": [
        r"severe headache", r"very bad headache", r"worst headache",
        r"bad headache", r"terrible headache",
    ],
    "headache": [r"headache", r"head ?ache"],
    "vision change": [
        r"vision", r"blurr", r"seeing (spots|stars|flashes)", r"can'?t see",
        r"cannot see",
    ],
    "fits": [r"\bfits?\b", r"\bfitting\b", r"seizure", r"convuls"],
    "heavy bleeding": [
        r"heavy bleeding", r"bleeding heavily", r"ha?emorrhag", r"lots of blood",
        r"severe bleeding",
    ],
    "vomiting": [r"vomit", r"throwing up"],
    "vomits everything": [
        r"vomit(s|ing)? everything", r"can'?t keep anything down",
        r"cannot keep anything down",
    ],
    "stomach pain": [
        r"stomach (pain|ache)", r"abdominal pain", r"tummy (pain|ache)",
        r"belly (pain|ache)", r"sore stomach",
    ],
    "very drowsy": [
        r"drowsy", r"very sleepy", r"hard to wake", r"difficult to wake",
        r"lethargic", r"unconscious", r"unresponsive",
    ],
    "dizziness": [r"dizz", r"light[- ]?headed"],
    "fainting": [r"faint", r"passed out", r"black(ed)? ?out"],
    "sudden swelling of face or hands": [
        r"swollen (face|hands)", r"swelling (of|in) (the )?(face|hands)",
        r"(face|facial|hand) swelling", r"puffy face",
    ],
    "pain under the ribs on the right": [
        r"under (the )?(right )?ribs", r"right upper", r"epigastric",
    ],
    "cannot drink or breastfeed": [
        r"can'?t (drink|breastfeed|feed)", r"cannot (drink|breastfeed|feed)",
        r"unable to (drink|breastfeed|feed)", r"not (drinking|breastfeeding|feeding)",
        r"refus(es|ing) (to )?(drink|feed|breastfeed)",
    ],
    # Stage 2b: signs used by the dangerous-combination patterns
    # (safety/combinations.py). On their own they do not raise the level.
    "fever": [r"(?<!hay )fever", r"high temperature", r"hot body"],
    "chills": [r"chills", r"shiver", r"\brigors?\b"],
    "stiff neck": [r"stiff neck", r"neck (is )?stiff", r"neck stiffness"],
    "rash": [r"\brash", r"purpur", r"petechia"],
    "cough": [r"cough"],
    "coughing blood": [
        r"cough(s|ing)? (up )?blood", r"blood in (the )?sputum", r"ha?emoptysis",
    ],
    "night sweats": [r"night sweat", r"sweat(s|ing)? at night"],
    "weight loss": [r"weight loss", r"losing weight", r"lost weight"],
    "painful urination": [
        r"(pain|burning)[a-z ]* (passing urine|urinat|peeing)", r"dysuria",
    ],
}
_COMPILED = {k: [re.compile(p) for p in v] for k, v in SIGN_PATTERNS.items()}

# A clause starting with one of these words is a negative finding
# ("no chest pain", "denies vomiting") and is ignored.
_NEGATION = re.compile(r"^\s*(no|not|denies|denied|without|nil|never|none)\b")
_CLAUSE_SPLIT = re.compile(r"[,;.\n]|\band\b|\bbut\b")


def detect_signs(text: str) -> set[str]:
    """Return the danger signs mentioned (and not negated) in free text."""
    found: set[str] = set()
    for clause in _CLAUSE_SPLIT.split((text or "").lower()):
        if not clause.strip() or _NEGATION.match(clause):
            continue
        for sign, patterns in _COMPILED.items():
            if any(p.search(clause) for p in patterns):
                found.add(sign)
    return found


# ------------------------------------------------------------ result

@dataclass
class Assessment:
    level: Optional[str] = None  # "URGENT", "PRIORITY" or None
    reasons: list[str] = field(default_factory=list)
    reading_problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    signs_found: set[str] = field(default_factory=set)
    missing: list[str] = field(default_factory=list)
    news2: Optional[news2_score.News2] = None
    patterns: list[Pattern] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)

    def _raise(self, level: str, reason: str) -> None:
        if level == "URGENT" or self.level is None:
            self.level = level
        self.reasons.append(f"[{level}] {reason}")

    def urgent(self, reason: str) -> None:
        self._raise("URGENT", reason)

    def priority(self, reason: str) -> None:
        if self.level == "URGENT":
            self.reasons.append(f"[PRIORITY] {reason}")
        else:
            self._raise("PRIORITY", reason)

    @property
    def banner(self) -> Optional[str]:
        return {"URGENT": URGENT_BANNER, "PRIORITY": PRIORITY_BANNER}.get(self.level or "")

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "banner": self.banner,
            "reasons": list(self.reasons),
            "reading_problems": list(self.reading_problems),
            "notes": list(self.notes),
            "missing": list(self.missing),
            "signs_found": sorted(self.signs_found),
            "news2": self.news2.to_dict() if self.news2 else None,
            "patterns": [x.to_dict() for x in self.patterns],
            "changes": [x.to_dict() for x in self.changes],
        }

    def to_text(self) -> str:
        lines = ["SAFETY CHECK (clinic software, fixed rules)"]
        if self.reading_problems:
            lines.append("Readings that do not make sense - please measure again:")
            lines += [f"  - {x}" for x in self.reading_problems]
        if self.banner:
            lines.append(self.banner)
            lines += [f"  - {x}" for x in self.reasons]
        else:
            lines.append("No danger signs found by the fixed rules.")
        if self.news2:
            lines.append(self.news2.summary())
        findings = [x.reason() for x in self.patterns if x.level is None]
        findings += [x.text for x in self.changes if x.level is None]
        if findings:
            lines.append("Other findings (do not change the level):")
            lines += [f"  - {x}" for x in findings]
        lines += [f"Note: {x}" for x in self.notes]
        if self.missing:
            lines.append("Missing readings: " + ", ".join(self.missing))
        return "\n".join(lines)


# ------------------------------------------------------------ checks

def _clean_readings(p: Patient, a: Assessment) -> dict[str, Optional[float]]:
    """Copy readings, dropping (and reporting) impossible values."""
    r = p.readings
    values: dict[str, Optional[float]] = {
        k: getattr(r, k) for k in PLAUSIBLE
    }
    for key, (label, low, high) in PLAUSIBLE.items():
        v = values[key]
        if v is None:
            continue
        if not (low <= v <= high):
            msg = f"{label} {v:g} is outside the possible range ({low}-{high})."
            if key == "blood_sugar_mmol" and v > high:
                msg += " It may be in mg/dL, not mmol/L. Check the unit."
            a.reading_problems.append(msg)
            values[key] = None

    sbp, dbp = values["bp_systolic"], values["bp_diastolic"]
    if sbp is not None and dbp is not None and dbp >= sbp:
        a.reading_problems.append(
            f"Blood pressure {sbp:g}/{dbp:g}: the bottom number is not lower "
            "than the top number."
        )
        values["bp_systolic"] = values["bp_diastolic"] = None

    if p.age is not None and not (0 <= p.age <= 120):
        a.reading_problems.append(f"Age {p.age:g} does not make sense.")
    if p.pregnant and p.sex == "M":
        a.reading_problems.append("Marked as pregnant but sex is M. Please check.")
    if p.pregnancy_weeks is not None and not (0 < p.pregnancy_weeks <= 45):
        a.reading_problems.append(
            f"Pregnancy of {p.pregnancy_weeks:g} weeks does not make sense."
        )
    return values


def _bp_str(sbp: Optional[float], dbp: Optional[float]) -> str:
    def part(x: Optional[float]) -> str:
        return "?" if x is None else f"{x:g}"
    return f"{part(sbp)}/{part(dbp)}"


def _missing(p: Patient) -> list[str]:
    r = p.readings
    out = []
    if r.bp_systolic is None or r.bp_diastolic is None:
        out.append("blood pressure")
    if r.pulse is None:
        out.append("pulse")
    if r.temperature_c is None:
        out.append("temperature")
    if r.blood_sugar_mmol is None and not r.blood_sugar_hi:
        out.append("blood sugar")
    if r.oxygen_pct is None:
        out.append("oxygen")
    if r.respiratory_rate is None:
        out.append("breathing rate")
    if r.consciousness is None:
        out.append("alertness")
    if p.age is None:
        out.append("age")
    if p.sex == "F" and p.pregnant is None and (p.age is None or 12 <= p.age <= 55):
        out.append("pregnancy status")
    return out


def _news2_for(v: dict[str, Any], *, age, pregnant, consciousness, on_oxygen,
               has_copd: bool = False) -> news2_score.News2:
    """NEWS2 from sanity-checked values (used for this check and earlier ones)."""
    return news2_score.score(
        age=age,
        pregnant=bool(pregnant),
        respiratory_rate=v.get("respiratory_rate"),
        oxygen_pct=v.get("oxygen_pct"),
        on_oxygen=on_oxygen,
        bp_systolic=v.get("bp_systolic"),
        pulse=v.get("pulse"),
        consciousness=consciousness,
        temperature_c=v.get("temperature_c"),
        has_copd=has_copd,
    )


def _apply_changes(p: Patient, v: dict[str, Optional[float]], a: Assessment,
                   history: Optional[list[dict[str, Any]]], now: datetime) -> None:
    """Compare with earlier checks (trends/changes.py). PRIORITY changes
    raise the level; findings are listed. Measured weight loss is also
    passed on as the sign "weight loss" (used by the TB check)."""
    if not history:
        return
    earlier = earlier_checks(
        history, PLAUSIBLE,
        lambda x: _news2_for(x, age=x.get("age_years"), pregnant=x.get("pregnant"),
                             consciousness=x.get("consciousness"),
                             on_oxygen=x.get("on_oxygen")),
        now)
    n = a.news2
    a.changes = find_changes(
        now=now,
        oxygen=v["oxygen_pct"],
        on_oxygen=p.readings.on_oxygen,
        weight=v["weight_kg"],
        temp=v["temperature_c"],
        news2_total=n.total if n and n.applies else None,
        earlier=earlier,
    )
    for c in a.changes:
        if c.level == "PRIORITY":
            a.priority(c.text)
        if c.key == "weight_loss":
            a.signs_found.add("weight loss")


def _apply_news2(p: Patient, v: dict[str, Optional[float]], a: Assessment) -> None:
    """Work out NEWS2 and let it RAISE (never lower) the level.

    [CHECK] How NEWS2 maps to our levels:
      - total 7 or more (high)      -> URGENT
      - total 5-6 (medium)          -> URGENT
      - one measurement scored 3    -> PRIORITY
    An incomplete score counts too: missing readings can only add points,
    so "at least 5" is already medium risk.
    """
    r = p.readings
    n = _news2_for(v, age=p.age, pregnant=p.is_pregnant, consciousness=r.consciousness,
                   on_oxygen=r.on_oxygen,
                   has_copd=any("copd" in c.lower() for c in p.condition_names))
    a.news2 = n
    if not n.applies:
        return
    at_least = "" if n.complete else "at least "
    if n.risk in ("high", "medium"):
        a.urgent(f"NEWS2 score {at_least}{n.total} ({n.risk} risk).")
    elif n.risk == "low-medium":
        names = [x["name"].lower() for x in n.parts if x["points"] == 3]
        a.priority(f"NEWS2: a single measurement scored 3 ({', '.join(names)}).")


def _apply_patterns(p: Patient, v: dict[str, Optional[float]], a: Assessment) -> None:
    """Dangerous combinations (safety/combinations.py). They can only RAISE
    the level; "finding only" patterns (e.g. TB screen) go in the list."""
    a.patterns = find_patterns(
        signs=a.signs_found,
        is_child=p.is_child,
        age=p.age,
        temp=v["temperature_c"],
        resp_rate=v["respiratory_rate"],
        sbp=v["bp_systolic"],
        dbp=v["bp_diastolic"],
        consciousness=p.readings.consciousness,
    )
    for x in a.patterns:
        if x.level == "URGENT":
            a.urgent(x.reason())
        elif x.level == "PRIORITY":
            a.priority(x.reason())


def assess(p: Patient, history: Optional[list[dict[str, Any]]] = None,
           now: Optional[datetime] = None) -> Assessment:
    """Run every fixed rule. `history` is the patient's earlier saved
    visits (database rows), used to find changes over time."""
    a = Assessment()
    v = _clean_readings(p, a)
    # Free text + structured symptoms + exam findings + alertness (see Patient.symptom_text)
    a.signs_found = signs = detect_signs(p.symptom_text())
    a.missing = _missing(p)

    sbp, dbp = v["bp_systolic"], v["bp_diastolic"]
    pulse, temp = v["pulse"], v["temperature_c"]
    sugar, spo2 = v["blood_sugar_mmol"], v["oxygen_pct"]

    _apply_news2(p, v, a)
    _apply_changes(p, v, a, history, now or datetime.now(timezone.utc))
    _apply_patterns(p, v, a)

    if p.is_child:
        a.notes.append(CHILD_NOTE)
        child_signs = signs & {
            "cannot drink or breastfeed", "vomits everything", "fits",
            "very drowsy", "trouble breathing",
        }
        for s in sorted(child_signs):
            a.urgent(f"Child danger sign: {s}.")
        if spo2 is not None and spo2 < LOW_OXYGEN:
            a.urgent(f"Oxygen {spo2:g}% is under {LOW_OXYGEN}%.")
        return a

    # --- Blood pressure
    severe_bp = (sbp is not None and sbp >= SEVERE_SYSTOLIC) or (
        dbp is not None and dbp >= SEVERE_DIASTOLIC
    )
    bp_text = _bp_str(sbp, dbp)
    bp_danger = signs & {
        "chest pain", "trouble breathing", "confusion", "weakness on one side",
        "very bad headache", "vision change", "fits",
    }
    if severe_bp and bp_danger:
        a.urgent(f"Blood pressure {bp_text} with {', '.join(sorted(bp_danger))}.")
    elif severe_bp:
        a.priority(
            f"Blood pressure {bp_text} with no danger symptoms recorded. "
            "Recheck BP after 5 minutes of rest."
        )

    low_bp_signs = signs & {"dizziness", "fainting", "confusion"}
    if sbp is not None and sbp < LOW_SYSTOLIC and low_bp_signs:
        a.urgent(f"Systolic BP {sbp:g} with {', '.join(sorted(low_bp_signs))}.")

    # --- Oxygen
    if spo2 is not None and spo2 < LOW_OXYGEN:
        reason = f"Oxygen {spo2:g}% is under {LOW_OXYGEN}%."
        if any("copd" in c.lower() for c in p.condition_names):
            reason += " Patient has COPD; their usual level may be lower."
        a.urgent(reason)

    # --- Pulse
    if pulse is not None and (pulse > HIGH_PULSE or pulse < LOW_PULSE):
        a.urgent(f"Pulse {pulse:g} is outside {LOW_PULSE}-{HIGH_PULSE}.")

    # --- Temperature and possible sepsis
    if temp is not None and (temp >= HIGH_TEMP or temp < LOW_TEMP):
        a.urgent(f"Temperature {temp:g} °C.")
    elif temp is not None and temp >= FEVER:
        sepsis = []
        if pulse is not None and pulse > SEPSIS_PULSE:
            sepsis.append(f"pulse {pulse:g}")
        if sbp is not None and sbp < SEPSIS_SYSTOLIC:
            sepsis.append(f"systolic BP {sbp:g}")
        sepsis += sorted(signs & {"confusion", "fast or deep breathing"})
        if sepsis:
            a.urgent(
                f"Fever {temp:g} °C with {', '.join(sepsis)}. Could be sepsis."
            )

    # --- Blood sugar
    if sugar is not None and sugar < LOW_SUGAR:
        a.urgent(f"Blood sugar {sugar:g} mmol/L is under {LOW_SUGAR:g}.")
    high_sugar = p.readings.blood_sugar_hi or (sugar is not None and sugar > HIGH_SUGAR)
    if high_sugar:
        sugar_text = 'meter reads "HI"' if p.readings.blood_sugar_hi else f"{sugar:g} mmol/L"
        sugar_danger = signs & {
            "vomiting", "vomits everything", "stomach pain",
            "fast or deep breathing", "confusion", "very drowsy",
        }
        if sugar_danger:
            a.urgent(f"Blood sugar {sugar_text} with {', '.join(sorted(sugar_danger))}.")
        else:
            a.priority(f"Blood sugar {sugar_text} with no danger symptoms recorded.")

    # --- Danger symptoms on their own
    for s in sorted(signs & {
        "chest pain", "trouble breathing", "fits", "heavy bleeding",
        "sudden weakness", "trouble speaking", "weakness on one side",
    }):
        a.urgent(f"Danger symptom: {s}.")

    # --- Pregnancy
    if p.is_pregnant:
        if (sbp is not None and sbp >= PREG_SEVERE_SYSTOLIC) or (
            dbp is not None and dbp >= PREG_SEVERE_DIASTOLIC
        ):
            a.urgent(f"Pregnant with blood pressure {_bp_str(sbp, dbp)}.")
        weeks_ok = p.pregnancy_weeks is None or p.pregnancy_weeks >= PREG_WEEKS
        if p.pregnancy_weeks is None:
            a.notes.append(
                "Pregnancy weeks not given. Pregnancy limits for 20+ weeks were applied."
            )
        high = (sbp is not None and sbp >= PREG_SYSTOLIC) or (
            dbp is not None and dbp >= PREG_DIASTOLIC
        )
        if weeks_ok and high:
            preg_signs = signs & {
                "headache", "very bad headache", "vision change",
                "pain under the ribs on the right", "sudden swelling of face or hands",
            }
            if preg_signs:
                a.urgent(
                    f"Pregnant with raised BP and {', '.join(sorted(preg_signs))}. "
                    "Could be pre-eclampsia."
                )
            else:
                a.priority("Pregnant with BP 140/90 or higher.")

    return a
