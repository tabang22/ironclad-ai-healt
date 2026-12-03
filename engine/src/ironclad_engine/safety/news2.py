"""NEWS2 - National Early Warning Score 2.

Source: Royal College of Physicians. National Early Warning Score (NEWS) 2:
Standardising the assessment of acute-illness severity in the NHS.
Updated report of a working party. London: RCP, 2017.
(Licence / permission to use in a product: to be confirmed - see
knowledge/sources and docs/DECISIONS.md D21.)

!!! A DOCTOR MUST CHECK EVERY NUMBER IN THIS FILE BEFORE REAL USE. !!!

What it does: gives 0-3 points for each of seven measurements and adds
them up. A higher total means a higher chance the person is getting
seriously ill. It is meant for adults (16 and over) who are not pregnant.

Only SpO2 Scale 1 is used. Scale 2 (for people with a known target of
88-92%, e.g. some COPD patients) must be chosen by a clinician, so it is
not applied automatically - a note is added instead.

Bands are written as "up to and including" limits so that in-between
values (e.g. 20.5 breaths/min or 35.05 °C) always fall into a band.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# Each band: (highest value in the band, points). Checked in order.
# Values above the last limit get the "above" points.
# [CHECK] Copied from the RCP NEWS2 chart (2017).
RESP_RATE_BANDS = [(8, 3), (11, 1), (20, 0), (24, 2)]
RESP_RATE_ABOVE = 3
SPO2_SCALE1_BANDS = [(91, 3), (93, 2), (95, 1)]
SPO2_SCALE1_ABOVE = 0
SYSTOLIC_BANDS = [(90, 3), (100, 2), (110, 1), (219, 0)]
SYSTOLIC_ABOVE = 3
PULSE_BANDS = [(40, 3), (50, 1), (90, 0), (110, 1), (130, 2)]
PULSE_ABOVE = 3
TEMP_BANDS = [(35.0, 3), (36.0, 1), (38.0, 0), (39.0, 1)]
TEMP_ABOVE = 2
OXYGEN_POINTS = {True: 2, False: 0}
# ACVPU: anything other than Alert scores 3 (new confusion included).
ALERTNESS_POINTS = {
    "alert": 0, "new confusion": 3, "voice": 3, "pain": 3, "unresponsive": 3,
}

# [CHECK] Trigger thresholds and responses (RCP 2017, chart 2).
MEDIUM_TOTAL = 5
HIGH_TOTAL = 7
ADULT_AGE = 16

RESPONSES = {
    "low": "Low risk. Ward-based response: continue routine monitoring.",
    "low-medium": (
        "Low-medium risk: one measurement scored 3. "
        "Urgent ward-based response: a clinician should review the patient."
    ),
    "medium": (
        "Medium risk. Urgent response: a clinician skilled in caring for "
        "acutely ill patients should review the patient urgently."
    ),
    "high": (
        "High risk. Emergency response: immediate review by a team able to "
        "manage critical illness; think about transfer to hospital."
    ),
}

LABELS = {
    "respiratory_rate": "Breathing rate",
    "oxygen_pct": "Oxygen (SpO2 scale 1)",
    "on_oxygen": "Extra oxygen",
    "bp_systolic": "Systolic blood pressure",
    "pulse": "Pulse",
    "consciousness": "Alertness",
    "temperature_c": "Temperature",
}


def _band(value: float, bands: list[tuple[float, int]], above: int) -> int:
    for limit, points in bands:
        if value <= limit:
            return points
    return above


@dataclass
class News2:
    """The result. `total` is None if NEWS2 does not apply to this person."""
    applies: bool = True
    total: Optional[int] = None
    complete: bool = False
    risk: Optional[str] = None          # low / low-medium / medium / high
    response: Optional[str] = None
    any_single_3: bool = False
    parts: list[dict] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "applies": self.applies,
            "total": self.total,
            "complete": self.complete,
            "risk": self.risk,
            "response": self.response,
            "any_single_3": self.any_single_3,
            "parts": [dict(x) for x in self.parts],
            "missing": list(self.missing),
            "notes": list(self.notes),
            "source": "Royal College of Physicians, NEWS2 (2017)",
        }

    def summary(self) -> str:
        if not self.applies:
            return "NEWS2: not used for this patient. " + " ".join(self.notes)
        if self.complete:
            text = f"NEWS2 score {self.total} ({self.risk} risk). {self.response}"
        else:
            text = (
                f"NEWS2 score at least {self.total} - INCOMPLETE, missing: "
                f"{', '.join(self.missing)}. Do not treat this as low risk."
            )
            if self.risk and self.risk != "low":
                text += f" Already {self.risk} risk: {self.response}"
        return text


def score(
    *,
    age: Optional[float],
    pregnant: bool,
    respiratory_rate: Optional[float],
    oxygen_pct: Optional[float],
    on_oxygen: Optional[bool],
    bp_systolic: Optional[float],
    pulse: Optional[float],
    consciousness: Optional[str],
    temperature_c: Optional[float],
    has_copd: bool = False,
) -> News2:
    """Work out NEWS2 from readings that have already been sanity-checked."""
    result = News2()
    if age is not None and age < ADULT_AGE:
        result.applies = False
        result.notes.append("NEWS2 is for adults (16 and over). Use a children's score.")
        return result
    if pregnant:
        result.applies = False
        result.notes.append(
            "NEWS2 is not for pregnant women. Use a maternal early-warning score."
        )
        return result
    if age is None:
        result.notes.append("Age not given: NEWS2 was worked out as for an adult.")
    if has_copd:
        result.notes.append(
            "Patient has COPD. If a clinician has set a target oxygen of 88-92%, "
            "the oxygen points should use SpO2 scale 2 instead (not done here)."
        )

    values = {
        "respiratory_rate": respiratory_rate,
        "oxygen_pct": oxygen_pct,
        "on_oxygen": on_oxygen,
        "bp_systolic": bp_systolic,
        "pulse": pulse,
        "consciousness": consciousness,
        "temperature_c": temperature_c,
    }
    rules = {
        "respiratory_rate": lambda v: _band(v, RESP_RATE_BANDS, RESP_RATE_ABOVE),
        "oxygen_pct": lambda v: _band(v, SPO2_SCALE1_BANDS, SPO2_SCALE1_ABOVE),
        "on_oxygen": lambda v: OXYGEN_POINTS[bool(v)],
        "bp_systolic": lambda v: _band(v, SYSTOLIC_BANDS, SYSTOLIC_ABOVE),
        "pulse": lambda v: _band(v, PULSE_BANDS, PULSE_ABOVE),
        "consciousness": lambda v: ALERTNESS_POINTS[v],
        "temperature_c": lambda v: _band(v, TEMP_BANDS, TEMP_ABOVE),
    }

    total = 0
    for key, v in values.items():
        if v is None:
            result.missing.append(LABELS[key].split(" (")[0].lower())
            result.parts.append({"name": LABELS[key], "value": None, "points": None})
            continue
        points = rules[key](v)
        total += points
        if points == 3:
            result.any_single_3 = True
        shown = {True: "yes", False: "no (room air)"}.get(v, v) if key == "on_oxygen" else v
        result.parts.append({"name": LABELS[key], "value": shown, "points": points})

    result.total = total
    result.complete = not result.missing

    if total >= HIGH_TOTAL:
        result.risk = "high"
    elif total >= MEDIUM_TOTAL:
        result.risk = "medium"
    elif result.any_single_3:
        result.risk = "low-medium"
    elif result.complete:
        result.risk = "low"
    # Incomplete and under every trigger: no risk band is given, because a
    # missing measurement could push it higher.
    result.response = RESPONSES.get(result.risk or "")
    return result
