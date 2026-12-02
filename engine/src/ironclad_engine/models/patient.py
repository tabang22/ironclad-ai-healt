"""Patient record: loading from JSON / dicts and formatting for Claude.

Privacy: the file number stays on this computer. It is never put into
the text sent to Claude. There is no field for a name or SA ID number.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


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


@dataclass
class Patient:
    file_number: Optional[str] = None
    age: Optional[float] = None
    sex: Optional[str] = None  # "F" or "M"
    pregnant: Optional[bool] = None
    pregnancy_weeks: Optional[float] = None
    readings: Readings = field(default_factory=Readings)
    symptoms: str = ""
    duration: str = ""
    conditions: list[str] = field(default_factory=list)
    medicines: list[str] = field(default_factory=list)

    @property
    def is_child(self) -> bool:
        return self.age is not None and self.age < 18

    @property
    def is_pregnant(self) -> bool:
        return bool(self.pregnant)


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
    )

    sex = data.get("sex")
    sex = str(sex).strip().upper()[:1] if sex else None

    return Patient(
        file_number=(str(data["file_number"]) if data.get("file_number") else None),
        age=_num(data.get("age")),
        sex=sex,
        pregnant=_bool(data.get("pregnant")),
        pregnancy_weeks=_num(data.get("pregnancy_weeks")),
        readings=readings,
        symptoms=str(data.get("symptoms") or "").strip(),
        duration=str(data.get("duration") or "").strip(),
        conditions=_list(data.get("conditions")),
        medicines=_list(data.get("medicines")),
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

    lines = [
        "PATIENT",
        f"- Age: {_fmt(p.age, 'years')}",
        f"- Sex: {p.sex or 'not given'}",
        f"- Pregnant: {preg}",
        "",
        "READINGS",
        f"- Blood pressure: {bp}",
        f"- Pulse: {_fmt(r.pulse, 'beats/min')}",
        f"- Temperature: {_fmt(r.temperature_c, '°C')}",
        f"- Blood sugar: {sugar}",
        f"- Oxygen: {_fmt(r.oxygen_pct, '%')}",
        f"- Weight: {_fmt(r.weight_kg, 'kg')}",
        "",
        "SYMPTOMS",
        f"- What the patient feels: {p.symptoms or 'not given'}",
        f"- For how long: {p.duration or 'not given'}",
        "",
        "HISTORY",
        f"- Known conditions: {', '.join(p.conditions) or 'not given'}",
        f"- Current medicines: {', '.join(p.medicines) or 'not given'}",
    ]
    return "\n".join(lines)
