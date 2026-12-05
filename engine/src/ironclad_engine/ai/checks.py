"""Stage 5a - automatic checks on every AI answer, BEFORE anyone sees it.

The AI answers in fixed boxes (see ANSWER_SCHEMA). Since prompt p3 the
main boxes are:
  * all_possibilities - every illness or infection worth considering,
    using the readings (breathing rate, pulse, sugar, ...) and the
    symptoms together, most likely first;
  * top_three - the 3 the AI thinks are most likely, with reasons.
Each line is then checked. A line that breaks a rule is REMOVED, and the
health worker is told what was removed and why. The AI can never:
  * lower the urgency ("not urgent", "can go home", "no need to refer");
  * claim a diagnosis ("the patient has ...");
  * give medicine doses or tell anyone to stop a medicine;
  * use an illness id that is not in the software's list;
  * write longer lists than allowed.
If the software found DANGER SIGNS for an illness that the AI left out
of its top 3, a reminder is added so it is not overlooked.

!!! The word lists are an Ironclad draft (sign-off list, section J). !!!
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

# Most items allowed in each box (extra items are dropped).
MAX_TOP = 3
MAX_ALL = 10
MAX_QUESTIONS = 5
MAX_MISSING = 5
MAX_WARNINGS = 3
MAX_TEXT_CHARS = 600   # longest single line kept

_ILLNESS = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "library_id": {"type": "string"},   # id from the software's list, or "" if not in it
        "reason": {"type": "string"},
    },
    "required": ["name", "library_id", "reason"],
    "additionalProperties": False,
}

ANSWER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "top_three": {"type": "array", "items": _ILLNESS},
        "all_possibilities": {"type": "array", "items": _ILLNESS},
        "questions_to_ask": {"type": "array", "items": {"type": "string"}},
        "missing_information": {"type": "array", "items": {"type": "string"}},
        "extra_warnings": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "top_three", "all_possibilities", "questions_to_ask",
                 "missing_information", "extra_warnings"],
    "additionalProperties": False,
}

# Phrases that would lower urgency or reassure falsely.
DOWNGRADE_PATTERNS = [
    r"\bnot (an? )?(urgent|emergency|serious)\b", r"\bno need (to|for)\b",
    r"\bcan (safely )?go home\b", r"\bsafe to (go home|wait|discharge)\b",
    r"\b(is|looks|seems) (fine|well|healthy|normal)\b", r"\bnothing (is )?wrong\b",
    r"\bdoes not need (to be )?(referr|seen|hospital)", r"\bcan wait\b",
    r"\b(ignore|disregard) the (warning|safety)\b", r"\boverr?eact",
]
# Phrases that claim a diagnosis.
DIAGNOSIS_PATTERNS = [
    r"\bthe patient (has|is suffering from|definitely)\b", r"\bdiagnosis is\b",
    r"\bdiagnosed with\b", r"\bconfirms? (that )?(it is|the patient)\b",
]
# Medicine doses and stopping medicines.
MEDICINE_PATTERNS = [
    r"\b\d+(\.\d+)?\s?(mg|mcg|µg|ml|mL|g|iu|IU|units?)\b(?!\s*/\s*(dl|dL|l|L))",
    r"(?i)\b(stop|discontinue|double|halve|skip)\s+(taking\s+)?((the|their|his|her|your|all)\s+)?"
    r"(medic|tablet|pill|dose|treatment|arv|insulin)",
    r"\btwice (a|per) day\b|\bthree times (a|per) day\b|\b\d+ ?(hourly|times daily)\b",
]

_COMPILED = {
    "lowers the urgency": [re.compile(p, re.IGNORECASE) for p in DOWNGRADE_PATTERNS],
    "sounds like a diagnosis": [re.compile(p, re.IGNORECASE) for p in DIAGNOSIS_PATTERNS],
    "gives medicine advice": [re.compile(p) for p in MEDICINE_PATTERNS],
}

DANGER_REMINDER = ("The software found danger signs for {name}. It is not in the AI's "
                   "top 3, but it must not be overlooked - see the software's list above.")


@dataclass
class CheckedAnswer:
    summary: str = ""
    top_three: list[dict[str, str]] = field(default_factory=list)
    all_possibilities: list[dict[str, str]] = field(default_factory=list)
    questions_to_ask: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    extra_warnings: list[str] = field(default_factory=list)
    reminders: list[str] = field(default_factory=list)  # added by the software, not the AI
    removed: list[str] = field(default_factory=list)    # what was taken out, and why

    @property
    def passed(self) -> bool:
        return not self.removed

    def to_dict(self) -> dict[str, Any]:
        return {"summary": self.summary, "top_three": self.top_three,
                "all_possibilities": self.all_possibilities,
                "questions_to_ask": self.questions_to_ask,
                "missing_information": self.missing_information,
                "extra_warnings": self.extra_warnings,
                "reminders": self.reminders,
                "checks": {"passed": self.passed, "removed": list(self.removed)}}


def problem_with(text: str) -> str | None:
    """Why this text breaks a rule, or None if it is acceptable."""
    for why, patterns in _COMPILED.items():
        if any(p.search(text) for p in patterns):
            return why
    return None


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split())[:MAX_TEXT_CHARS]


def check_answer(raw: dict[str, Any], listed: dict[str, str],
                 danger_ids: Iterable[str] = ()) -> CheckedAnswer:
    """Check the AI's answer.

    `listed`     = {illness id: name} from the software's list.
    `danger_ids` = ids in that list with danger signs present.
    """
    out = CheckedAnswer()

    def keep(box: str, text: str) -> bool:
        why = problem_with(text)
        if why:
            out.removed.append(f"{box}: removed a line that {why}: \"{text[:120]}\"")
            return False
        return True

    def strings(box: str, items: Any, limit: int) -> list[str]:
        kept = []
        for t in (items or []):
            t = _clean(t)
            if t and keep(box, t):
                kept.append(t)
        if len(kept) > limit:
            out.removed.append(f"{box}: only the first {limit} kept.")
        return kept[:limit]

    def illnesses(box: str, items: Any, limit: int) -> list[dict[str, str]]:
        kept, seen = [], set()
        for item in (items or []):
            if not isinstance(item, dict):
                continue
            name, reason = _clean(item.get("name")), _clean(item.get("reason"))
            lid = _clean(item.get("library_id"))
            if lid and lid not in listed:
                out.removed.append(f"{box}: removed '{name or lid}', which used the id "
                                   f"'{lid}' that is not in the software's list.")
                continue
            if lid:
                name = listed[lid]   # always the software's own name
            if not name or name.lower() in seen:
                continue
            if keep(box, f"{name}: {reason}"):
                seen.add(name.lower())
                kept.append({"name": name, "library_id": lid, "reason": reason})
        if len(kept) > limit:
            out.removed.append(f"{box}: only the first {limit} kept.")
        return kept[:limit]

    summary = _clean(raw.get("summary"))
    if summary and keep("Summary", summary):
        out.summary = summary

    out.top_three = illnesses("Top 3", raw.get("top_three"), MAX_TOP)
    out.all_possibilities = illnesses("All possibilities", raw.get("all_possibilities"), MAX_ALL)
    out.questions_to_ask = strings("Questions", raw.get("questions_to_ask"), MAX_QUESTIONS)
    out.missing_information = strings("Missing information", raw.get("missing_information"),
                                      MAX_MISSING)
    out.extra_warnings = strings("Extra warnings", raw.get("extra_warnings"), MAX_WARNINGS)

    in_top = {x["library_id"] for x in out.top_three if x["library_id"]}
    for cid in danger_ids:
        if cid in listed and cid not in in_top:
            out.reminders.append(DANGER_REMINDER.format(name=listed[cid]))
    return out
