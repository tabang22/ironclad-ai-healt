"""Changes over time (Stage 2c): compare this check with earlier checks.

!!! A DOCTOR MUST CHECK EVERY RULE AND NUMBER HERE BEFORE REAL USE. !!!

Rules (each states its source, or says plainly that it is an Ironclad
draft with no published number):
  1. Oxygen fell 3 points or more since the last check     -> PRIORITY
     (BTS oxygen guideline 2017: a fall of 3% or more should prompt a
     fuller assessment.) Not compared if extra oxygen changed.
  2. NEWS2 rose 2 points or more since the last check      -> PRIORITY
     (Ironclad draft number. RCP NEWS2 2017 asks for the trend to be
     watched but sets no number.)
  3. Weight fell more than 5% within 6 months              -> finding
     (GLIM criteria 2019: weight loss >5% in 6 months is significant.)
     Also passed on as the sign "weight loss" (used by the TB check).
  4. Fever at this check and the check(s) just before it   -> finding
     (A description only: no limit other than fever 38 °C.)
"Finding" means it is shown but does not change the warning level.

Only earlier checks from the last LOOKBACK_DAYS are used, and rules 1, 2
and 4 only use checks from the last RECENT_DAYS. Earlier readings that
are impossible (outside the plausible ranges) are ignored.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

# [CHECK] Limits.
OXYGEN_DROP = 3            # percentage points (BTS 2017)
NEWS2_RISE = 2             # points (Ironclad draft)
WEIGHT_LOSS_PCT = 5.0      # per cent within WEIGHT_DAYS (GLIM 2019)
WEIGHT_DAYS = 183          # about 6 months
FEVER_C = 38.0
RECENT_DAYS = 30           # Ironclad draft: "the last check" must be this recent
LOOKBACK_DAYS = 183

SOURCES = {
    "oxygen_drop": "British Thoracic Society guideline for oxygen use in adults "
                   "(O'Driscoll et al., Thorax 2017;72 Suppl 1)",
    "news2_rise": "Ironclad draft number (RCP NEWS2 2017 advises watching the trend)",
    "weight_loss": "GLIM criteria for malnutrition (Cederholm et al., Clin Nutr 2019)",
    "fever_repeat": "Description only (fever = 38 °C or higher)",
}


@dataclass
class Change:
    key: str
    level: Optional[str]     # "PRIORITY" or None (finding only)
    text: str

    def to_dict(self) -> dict:
        return {"key": self.key, "level": self.level, "text": self.text,
                "source": SOURCES[self.key]}


@dataclass
class EarlierCheck:
    """One earlier visit, with impossible values removed."""
    when: datetime
    values: dict[str, Any]
    news2_total: Optional[int] = None
    news2_complete: bool = False


def _when(value: Any) -> Optional[datetime]:
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _day(t: datetime) -> str:
    return f"{t.day} {t:%b %Y}"


def earlier_checks(
    visits: list[dict[str, Any]],
    plausible: dict[str, tuple[str, float, float]],
    news2_of: Callable[[dict[str, Any]], Any],
    now: datetime,
) -> list[EarlierCheck]:
    """Turn saved visit rows into EarlierChecks, newest first.

    `plausible` is rules.PLAUSIBLE; `news2_of(values)` works out NEWS2 for
    one earlier visit (passed in so the same rules are used both times).
    """
    out = []
    for row in visits or []:
        when = _when(row.get("recorded_at"))
        if when is None or when > now or now - when > timedelta(days=LOOKBACK_DAYS):
            continue
        values: dict[str, Any] = {}
        for key, (_label, low, high) in plausible.items():
            v = row.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high:
                values[key] = float(v)
        for key in ("consciousness", "on_oxygen", "age_years", "pregnant"):
            values[key] = row.get(key)
        n = news2_of(values)
        out.append(EarlierCheck(when, values,
                                n.total if n and n.applies else None,
                                bool(n and n.applies and n.complete)))
    return sorted(out, key=lambda c: c.when, reverse=True)


def find_changes(
    *,
    now: datetime,
    oxygen: Optional[float],
    on_oxygen: Optional[bool],
    weight: Optional[float],
    temp: Optional[float],
    news2_total: Optional[int],
    earlier: list[EarlierCheck],
) -> list[Change]:
    """Compare this check (already sanity-checked) with earlier checks."""
    out: list[Change] = []
    recent = [c for c in earlier if now - c.when <= timedelta(days=RECENT_DAYS)]

    # 1. Oxygen fall since the last check that measured oxygen.
    last_o2 = next((c for c in recent if c.values.get("oxygen_pct") is not None), None)
    if oxygen is not None and last_o2:
        before = last_o2.values["oxygen_pct"]
        same_oxygen = bool(last_o2.values.get("on_oxygen")) == bool(on_oxygen)
        if same_oxygen and before - oxygen >= OXYGEN_DROP:
            out.append(Change("oxygen_drop", "PRIORITY",
                              f"Oxygen fell from {before:g}% to {oxygen:g}% since the check "
                              f"on {_day(last_o2.when)}. A fall of {OXYGEN_DROP} points or "
                              "more needs a fuller assessment today."))

    # 2. NEWS2 rise since the last check with a complete score.
    last_n = next((c for c in recent if c.news2_complete), None)
    if news2_total is not None and last_n and news2_total - last_n.news2_total >= NEWS2_RISE:
        out.append(Change("news2_rise", "PRIORITY",
                          f"Early-warning score (NEWS2) rose from {last_n.news2_total} to "
                          f"{news2_total} since the check on {_day(last_n.when)}."))

    # 3. Weight loss within about 6 months (compared with the highest weight).
    window = [c for c in earlier if now - c.when <= timedelta(days=WEIGHT_DAYS)
              and c.values.get("weight_kg") is not None]
    if weight is not None and window:
        top = max(window, key=lambda c: c.values["weight_kg"])
        before = top.values["weight_kg"]
        pct = (before - weight) / before * 100
        if pct > WEIGHT_LOSS_PCT:
            out.append(Change("weight_loss", None,
                              f"Weight fell {pct:.0f}% (from {before:g} kg on {_day(top.when)} "
                              f"to {weight:g} kg). Losing more than {WEIGHT_LOSS_PCT:g}% in "
                              "6 months is significant: ask about it and look for a cause."))

    # 4. Fever at this check and the check(s) just before it.
    if temp is not None and temp >= FEVER_C:
        streak = []
        for c in recent:
            t = c.values.get("temperature_c")
            if t is None or t < FEVER_C:
                break
            streak.append(c)
        if streak:
            out.append(Change("fever_repeat", None,
                              f"Fever at {len(streak) + 1} checks in a row, since "
                              f"{_day(streak[-1].when)}."))
    return out
