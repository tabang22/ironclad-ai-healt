"""Patient record: its shape, loading from JSON / dicts, and text for Claude.

A patient record has:
  - basic details (age, sex, pregnancy)
  - readings (vital signs)
  - symptoms: free text AND/OR a structured list (what, where, how long,
    how severe, present or absent)
  - examination findings (what the health worker found on examining)
  - medical history: conditions, medicines, allergies, risk factors

Every new part is optional, so older patient files keep working.

Privacy: the file number stays on this computer. It is never put into
the text sent to Claude. There is no field for a name or SA ID number.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

# ------------------------------------------------------- allowed values

# Level of alertness, using the "ACVPU" scale that early-warning scores use:
# Alert, new Confusion, responds to Voice, responds to Pain, Unresponsive.
CONSCIOUSNESS_LEVELS = ("alert", "new confusion", "voice", "pain", "unresponsive")
SEVERITIES = ("mild", "moderate", "severe")
ALLERGY_SEVERITIES = ("mild", "moderate", "severe", "unknown")
CONDITION_STATUSES = ("active", "past", "unknown")


# --------------------------------------------------------------- shapes

@dataclass
class Readings:
    bp_systolic: Optional[float] = None
    bp_diastolic: Optional[float] = None
    pulse: Optional[float] = None
    temperature_c: Optional[float] = None
    blood_sugar_mmol: Optional[float] = None
    blood_sugar_hi: bool = False  # meter showed "HI" (above its range)
    oxygen_pct: Optional[float] = None
    weight_kg: Optional[float] = None
    # Added in Stage 1. Recorded and sent to Claude; the safety rules
    # start scoring them in Stage 2 (early-warning scores).
    respiratory_rate: Optional[float] = None  # breaths per minute
    consciousness: Optional[str] = None       # one of CONSCIOUSNESS_LEVELS
    on_oxygen: Optional[bool] = None          # receiving extra oxygen?


@dataclass
class Symptom:
    """One symptom, e.g. abdominal pain, lower right, severe, 1 day.

    present=False records that the patient was asked and does NOT have
    it ("no vomiting"). That matters: it can count against a possible
    condition later.
    """
    name: str
    present: bool = True
    site: Optional[str] = None             # where on the body
    duration_days: Optional[float] = None  # how long, in days (0.5 = 12 hours)
    severity: Optional[str] = None         # one of SEVERITIES
    onset: Optional[str] = None            # e.g. "sudden", "gradual"
    notes: Optional[str] = None
    code: Optional[str] = None             # id from the symptom list (knowledge/findings/symptoms.yaml)
    entered_as: Optional[str] = None       # the words originally typed, if the list renamed it


@dataclass
class ExamFinding:
    """Something the health worker found on examination, e.g. neck stiffness."""
    name: str
    present: bool = True
    site: Optional[str] = None
    detail: Optional[str] = None
    code: Optional[str] = None


@dataclass
class Condition:
    """A known medical condition, e.g. hypertension, past TB."""
    name: str
    status: str = "active"  # one of CONDITION_STATUSES
    since_year: Optional[int] = None
    notes: Optional[str] = None


@dataclass
class Medication:
    name: str
    dose: Optional[str] = None       # as written, e.g. "500 mg"
    frequency: Optional[str] = None  # e.g. "twice a day"
    notes: Optional[str] = None


@dataclass
class Allergy:
    substance: str
    reaction: Optional[str] = None  # e.g. "rash", "swelling"
    severity: str = "unknown"       # one of ALLERGY_SEVERITIES


@dataclass
class Patient:
    file_number: Optional[str] = None
    age: Optional[float] = None
    sex: Optional[str] = None  # "F" or "M"
    pregnant: Optional[bool] = None
    pregnancy_weeks: Optional[float] = None
    readings: Readings = field(default_factory=Readings)
    symptoms: str = ""   # free text, as the patient or nurse wrote it
    duration: str = ""   # free text, e.g. "3 days"
    structured_symptoms: list[Symptom] = field(default_factory=list)
    exam_findings: list[ExamFinding] = field(default_factory=list)
    conditions: list[Condition] = field(default_factory=list)
    medicines: list[Medication] = field(default_factory=list)
    allergies: list[Allergy] = field(default_factory=list)
    no_known_allergies: bool = False  # True only if the patient was asked
    risk_factors: list[str] = field(default_factory=list)  # e.g. "smoker"

    @property
    def is_child(self) -> bool:
        return self.age is not None and self.age < 18

    @property
    def is_pregnant(self) -> bool:
        return bool(self.pregnant)

    @property
    def condition_names(self) -> list[str]:
        return [c.name for c in self.conditions]

    @property
    def medicine_names(self) -> list[str]:
        return [m.name for m in self.medicines]

    def symptom_text(self) -> str:
        """All symptom information as one text, for the safety rules' danger-word check.

        Combines the free text with every structured symptom and
        examination finding that is PRESENT, so a danger sign is caught
        however it was entered. Absent ones ("no chest pain") are left
        out. Parts are joined with ". " so each is checked on its own.
        """
        parts = [self.symptoms] if self.symptoms.strip() else []
        for item in [*self.structured_symptoms, *self.exam_findings]:
            if not item.present:
                continue
            parts.append(f"{item.site} {item.name}" if item.site else item.name)
            parts.append(item.name)
            # Keep the nurse's own words too, in case they hold a danger word.
            entered = getattr(item, "entered_as", None)
            if entered:
                parts.append(entered)
        # [CHECK] Reduced alertness is passed on as the matching danger
        # words, so the existing combination rules (e.g. confusion with
        # high blood sugar) also fire when it is entered as a reading.
        level = self.readings.consciousness
        if level == "new confusion":
            parts.append("confusion")
        elif level in ("voice", "pain", "unresponsive"):
            parts.append("very drowsy")
        return ". ".join(parts)


# ---------------------------------------------------------------- parsing

def _num(value: Any) -> Optional[float]:
    """Turn '120', 120, ' 36.5 ' into a float. Blank / None -> None."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value).strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"Not a number: {value!r}") from exc


def parse_bp(text: Any) -> tuple[Optional[float], Optional[float]]:
    """Parse '150/95' into (150.0, 95.0). Blank -> (None, None)."""
    if text is None or not str(text).strip():
        return None, None
    parts = str(text).replace(" ", "").split("/")
    if len(parts) != 2:
        raise ValueError(f"Blood pressure must look like 150/95, got {text!r}")
    return _num(parts[0]), _num(parts[1])


def parse_sugar(value: Any) -> tuple[Optional[float], bool]:
    """Return (mmol/L value, meter_read_HI)."""
    if value is not None and str(value).strip().upper() == "HI":
        return None, True
    return _num(value), False


def _list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    return [str(v).strip() for v in value if str(v).strip()]


def _bool(value: Any) -> Optional[bool]:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"y", "yes", "true", "1"}:
        return True
    if text in {"n", "no", "false", "0"}:
        return False
    raise ValueError(f"Expected yes/no, got {value!r}")


def _text(value: Any) -> Optional[str]:
    """Trimmed text, or None if blank."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _choice(value: Any, allowed: tuple[str, ...], what: str) -> Optional[str]:
    """Lower-case text that must be one of the allowed values (or blank)."""
    text = _text(value)
    if text is None:
        return None
    text = text.lower()
    if text not in allowed:
        raise ValueError(f"{what} must be one of: {', '.join(allowed)}. Got {value!r}")
    return text


def _not_negative(value: Optional[float], what: str) -> Optional[float]:
    if value is not None and value < 0:
        raise ValueError(f"{what} cannot be negative, got {value:g}")
    return value


def _items(value: Any, what: str, allowed_keys: set[str], main_key: str) -> list[dict[str, Any]]:
    """Read a list whose items are either plain text or small dictionaries.

    Plain text like "penicillin" becomes {main_key: "penicillin"}.
    Unknown keys are refused, so a typing mistake such as "severty" is
    reported instead of silently ignored.
    """
    if value is None or value == "":
        return []
    if isinstance(value, str):
        value = _list(value)
    if not isinstance(value, list):
        raise ValueError(f"{what} must be a list")
    out: list[dict[str, Any]] = []
    for item in value:
        if isinstance(item, str):
            if item.strip():
                out.append({main_key: item.strip()})
            continue
        if not isinstance(item, dict):
            raise ValueError(f"Each item in {what} must be text or an object")
        unknown = set(item) - allowed_keys
        if unknown:
            raise ValueError(f"Unknown field(s) in {what}: {', '.join(sorted(unknown))}")
        if not _text(item.get(main_key)):
            raise ValueError(f"Each item in {what} needs a {main_key!r}")
        out.append(item)
    return out


def _symptoms(value: Any) -> list[Symptom]:
    keys = {"name", "present", "site", "duration_days", "severity", "onset", "notes", "code",
            "entered_as"}
    out = []
    for d in _items(value, "structured_symptoms", keys, "name"):
        present = _bool(d.get("present"))
        out.append(Symptom(
            name=_text(d["name"]),
            present=True if present is None else present,
            site=_text(d.get("site")),
            duration_days=_not_negative(_num(d.get("duration_days")), "Symptom duration"),
            severity=_choice(d.get("severity"), SEVERITIES, "Symptom severity"),
            onset=_text(d.get("onset")),
            notes=_text(d.get("notes")),
            code=_text(d.get("code")),
            entered_as=_text(d.get("entered_as")),
        ))
    return out


def _exam_findings(value: Any) -> list[ExamFinding]:
    keys = {"name", "present", "site", "detail", "code"}
    out = []
    for d in _items(value, "exam_findings", keys, "name"):
        present = _bool(d.get("present"))
        out.append(ExamFinding(
            name=_text(d["name"]),
            present=True if present is None else present,
            site=_text(d.get("site")),
            detail=_text(d.get("detail")),
            code=_text(d.get("code")),
        ))
    return out


def _conditions(value: Any) -> list[Condition]:
    keys = {"name", "status", "since_year", "notes"}
    out = []
    for d in _items(value, "conditions", keys, "name"):
        year = _num(d.get("since_year"))
        out.append(Condition(
            name=_text(d["name"]),
            status=_choice(d.get("status"), CONDITION_STATUSES, "Condition status") or "active",
            since_year=int(year) if year is not None else None,
            notes=_text(d.get("notes")),
        ))
    return out


def _medicines(value: Any) -> list[Medication]:
    keys = {"name", "dose", "frequency", "notes"}
    return [
        Medication(
            name=_text(d["name"]),
            dose=_text(d.get("dose")),
            frequency=_text(d.get("frequency")),
            notes=_text(d.get("notes")),
        )
        for d in _items(value, "medicines", keys, "name")
    ]


def _allergies(value: Any) -> list[Allergy]:
    keys = {"substance", "reaction", "severity"}
    return [
        Allergy(
            substance=_text(d["substance"]),
            reaction=_text(d.get("reaction")),
            severity=_choice(d.get("severity"), ALLERGY_SEVERITIES, "Allergy severity") or "unknown",
        )
        for d in _items(value, "allergies", keys, "substance")
    ]


def patient_from_dict(data: dict[str, Any]) -> Patient:
    r = data.get("readings", {}) or {}

    sys_bp = _num(r.get("bp_systolic"))
    dia_bp = _num(r.get("bp_diastolic"))
    if "bp" in r:  # also accept "bp": "150/95"
        sys_bp, dia_bp = parse_bp(r["bp"])

    sugar, sugar_hi = parse_sugar(r.get("blood_sugar_mmol"))

    readings = Readings(
        bp_systolic=sys_bp,
        bp_diastolic=dia_bp,
        pulse=_num(r.get("pulse")),
        temperature_c=_num(r.get("temperature_c")),
        blood_sugar_mmol=sugar,
        blood_sugar_hi=sugar_hi or bool(r.get("blood_sugar_hi", False)),
        oxygen_pct=_num(r.get("oxygen_pct")),
        weight_kg=_num(r.get("weight_kg")),
        respiratory_rate=_not_negative(_num(r.get("respiratory_rate")), "Breathing rate"),
        consciousness=_choice(r.get("consciousness"), CONSCIOUSNESS_LEVELS, "Alertness"),
        on_oxygen=_bool(r.get("on_oxygen")),
    )

    sex = data.get("sex")
    sex = str(sex).strip().upper()[:1] if sex else None

    allergies = _allergies(data.get("allergies"))
    no_known_allergies = bool(_bool(data.get("no_known_allergies")))
    if allergies and no_known_allergies:
        raise ValueError("Allergies are listed but 'no known allergies' is also ticked")

    return Patient(
        file_number=(str(data["file_number"]) if data.get("file_number") else None),
        age=_num(data.get("age")),
        sex=sex,
        pregnant=_bool(data.get("pregnant")),
        pregnancy_weeks=_num(data.get("pregnancy_weeks")),
        readings=readings,
        symptoms=str(data.get("symptoms") or "").strip(),
        duration=str(data.get("duration") or "").strip(),
        structured_symptoms=_symptoms(data.get("structured_symptoms")),
        exam_findings=_exam_findings(data.get("exam_findings")),
        conditions=_conditions(data.get("conditions")),
        medicines=_medicines(data.get("medicines")),
        allergies=allergies,
        no_known_allergies=no_known_allergies,
        risk_factors=_list(data.get("risk_factors")),
    )


def load_patient(path: str | Path) -> Patient:
    with open(path, encoding="utf-8") as f:
        return patient_from_dict(json.load(f))


# ---------------------------------------------------------- formatting

def _fmt(value: Optional[float], unit: str = "") -> str:
    if value is None:
        return "not given"
    text = f"{value:g}"
    return f"{text} {unit}".strip()


def _days(value: float) -> str:
    if value < 1:
        return f"{value * 24:g} hours"
    return f"{value:g} day" + ("" if value == 1 else "s")


def _describe_symptom(s: Symptom) -> str:
    text = f"{s.site} {s.name}" if s.site else s.name
    extras = [x for x in (
        s.severity,
        f"{s.onset} onset" if s.onset else None,
        f"for {_days(s.duration_days)}" if s.duration_days is not None else None,
        s.notes,
    ) if x]
    return text + (f" ({', '.join(extras)})" if extras else "")


def _describe_finding(f: ExamFinding) -> str:
    text = f"{f.site} {f.name}" if f.site else f.name
    return text + (f" ({f.detail})" if f.detail else "")


def _describe_condition(c: Condition) -> str:
    extras = [x for x in (
        c.status if c.status != "active" else None,
        f"since {c.since_year}" if c.since_year else None,
        c.notes,
    ) if x]
    return c.name + (f" ({', '.join(extras)})" if extras else "")


def _describe_medicine(m: Medication) -> str:
    extras = [x for x in (m.dose, m.frequency, m.notes) if x]
    return m.name + (f" ({', '.join(extras)})" if extras else "")


def _describe_allergy(a: Allergy) -> str:
    extras = [x for x in (
        a.reaction,
        f"{a.severity} severity" if a.severity != "unknown" else None,
    ) if x]
    return a.substance + (f" ({', '.join(extras)})" if extras else "")


def _join(items: list[str]) -> str:
    return "; ".join(items) if items else "not given"


def to_prompt_text(p: Patient) -> str:
    """Describe the patient for Claude. Never includes the file number."""
    r = p.readings
    if r.bp_systolic is None and r.bp_diastolic is None:
        bp = "not given"
    else:
        bp = f"{_fmt(r.bp_systolic)}/{_fmt(r.bp_diastolic)} mmHg"

    if r.blood_sugar_hi:
        sugar = 'meter reads "HI" (above meter range)'
    else:
        sugar = _fmt(r.blood_sugar_mmol, "mmol/L")

    if p.pregnant is None:
        preg = "not stated"
    elif p.pregnant:
        preg = "yes, " + (
            f"{p.pregnancy_weeks:g} weeks" if p.pregnancy_weeks is not None
            else "weeks not given"
        )
    else:
        preg = "no"

    on_oxygen = {None: "not stated", True: "yes", False: "no"}[r.on_oxygen]

    present = [_describe_symptom(s) for s in p.structured_symptoms if s.present]
    absent = [_describe_symptom(s) for s in p.structured_symptoms if not s.present]
    found = [_describe_finding(f) for f in p.exam_findings if f.present]
    not_found = [_describe_finding(f) for f in p.exam_findings if not f.present]

    if p.allergies:
        allergies = _join([_describe_allergy(a) for a in p.allergies])
    elif p.no_known_allergies:
        allergies = "none known (patient asked)"
    else:
        allergies = "not given"

    lines = [
        "PATIENT",
        f"- Age: {_fmt(p.age, 'years')}",
        f"- Sex: {p.sex or 'not given'}",
        f"- Pregnant: {preg}",
        "",
        "READINGS",
        f"- Blood pressure: {bp}",
        f"- Pulse: {_fmt(r.pulse, 'beats/min')}",
        f"- Breathing rate: {_fmt(r.respiratory_rate, 'breaths/min')}",
        f"- Temperature: {_fmt(r.temperature_c, '°C')}",
        f"- Oxygen: {_fmt(r.oxygen_pct, '%')}",
        f"- Receiving extra oxygen: {on_oxygen}",
        f"- Alertness (ACVPU): {r.consciousness or 'not given'}",
        f"- Blood sugar: {sugar}",
        f"- Weight: {_fmt(r.weight_kg, 'kg')}",
        "",
        "SYMPTOMS",
        f"- What the patient feels: {p.symptoms or 'not given'}",
        f"- For how long: {p.duration or 'not given'}",
        f"- Symptoms recorded as present: {_join(present)}",
        f"- Asked about and NOT present: {_join(absent)}",
        "",
        "EXAMINATION",
        f"- Found: {_join(found)}",
        f"- Checked and NOT found: {_join(not_found)}",
        "",
        "HISTORY",
        f"- Known conditions: {_join([_describe_condition(c) for c in p.conditions])}",
        f"- Current medicines: {_join([_describe_medicine(m) for m in p.medicines])}",
        f"- Allergies: {allergies}",
        f"- Risk factors: {_join(p.risk_factors)}",
    ]
    return "\n".join(lines)
