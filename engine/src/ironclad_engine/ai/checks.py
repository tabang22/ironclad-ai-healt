"""Stage 5a - automatic checks on every AI answer, BEFORE anyone sees it.

The AI answers in fixed boxes (see ANSWER_SCHEMA). Each line is then
checked. A line that breaks a rule is REMOVED, and the health worker is
told what was removed and why. The AI can never:
  * lower the urgency ("not urgent", "can go home", "no need to refer");
  * claim a diagnosis ("the patient has ...");
  * give medicine doses or tell anyone to stop a medicine;
  * comment on an illness id that is not in the software's list;
  * write longer lists than allowed.

!!! The word lists are an Ironclad draft (sign-off list, section J). !!!
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Most items allowed in each box (extra items are dropped).
MAX_LISTED = 4
MAX_OTHER = 3
MAX_QUESTIONS = 5
MAX_MISSING = 5
MAX_WARNINGS = 3
MAX_TEXT_CHARS = 600   # longest single line kept

ANSWER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "about_listed": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "comment": {"type": "string"}},
            "required": ["id", "comment"], "additionalProperties": False}},
        "other_possibilities": {"type": "array", "items": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "reason": {"type": "string"}},
            "required": ["name", "reason"], "additionalProperties": False}},
        "questions_to_ask": {"type": "array", "items": {"type": "string"}},
        "missing_information": {"type": "array", "items": {"type": "string"}},
        "extra_warnings": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "about_listed", "other_possibilities", "questions_to_ask",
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


@dataclass
class CheckedAnswer:
    summary: str = ""
    about_listed: list[dict[str, str]] = field(default_factory=list)
    other_possibilities: list[dict[str, str]] = field(default_factory=list)
    questions_to_ask: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    extra_warnings: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)   # what was taken out, and why

    @property
    def passed(self) -> bool:
        return not self.removed

    def to_dict(self) -> dict[str, Any]:
        return {"summary": self.summary, "about_listed": self.about_listed,
                "other_possibilities": self.other_possibilities,
                "questions_to_ask": self.questions_to_ask,
                "missing_information": self.missing_information,
                "extra_warnings": self.extra_warnings,
                "checks": {"passed": self.passed, "removed": list(self.removed)}}


def problem_with(text: str) -> str | None:
    """Why this text breaks a rule, or None if it is acceptable."""
    for why, patterns in _COMPILED.items():
        if any(p.search(text) for p in patterns):
            return why
    return None


def _clean(text: Any) -> str:
    return " ".join(str(text or "").split())[:MAX_TEXT_CHARS]


def check_answer(raw: dict[str, Any], listed: dict[str, str]) -> CheckedAnswer:
    """Check the AI's answer. `listed` = {illness id: name} from the software's list."""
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

    summary = _clean(raw.get("summary"))
    if summary and keep("Summary", summary):
        out.summary = summary

    seen = set()
    for item in raw.get("about_listed") or []:
        cid, comment = _clean(item.get("id")), _clean(item.get("comment"))
        if cid not in listed:
            out.removed.append(f"About the listed illnesses: removed a comment on "
                               f"'{cid}', which is not in the software's list.")
        elif cid in seen or not comment:
            continue
        elif keep(f"About {listed[cid]}", comment):
            seen.add(cid)
            out.about_listed.append({"id": cid, "name": listed[cid], "comment": comment})
    if len(out.about_listed) > MAX_LISTED:
        out.removed.append(f"About the listed illnesses: only the first {MAX_LISTED} kept.")
        out.about_listed = out.about_listed[:MAX_LISTED]

    listed_names = {n.lower() for n in listed.values()}
    for item in raw.get("other_possibilities") or []:
        name, reason = _clean(item.get("name")), _clean(item.get("reason"))
        if not name or name.lower() in listed_names:
            continue
        if keep("Other possibilities", f"{name}: {reason}"):
            out.other_possibilities.append({"name": name, "reason": reason})
    if len(out.other_possibilities) > MAX_OTHER:
        out.removed.append(f"Other possibilities: only the first {MAX_OTHER} kept.")
        out.other_possibilities = out.other_possibilities[:MAX_OTHER]

    out.questions_to_ask = strings("Questions", raw.get("questions_to_ask"), MAX_QUESTIONS)
    out.missing_information = strings("Missing information", raw.get("missing_information"),
                                      MAX_MISSING)
    out.extra_warnings = strings("Extra warnings", raw.get("extra_warnings"), MAX_WARNINGS)
    return out
