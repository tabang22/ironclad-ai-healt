"""The medical knowledge base: load it and check it (Stage 3a).

The knowledge itself is text files a clinician can read, in /knowledge:
    knowledge/kb.yaml                 version of the whole knowledge base
    knowledge/sources/sources.yaml    the SOURCE REGISTER (reference books)
    knowledge/findings/symptoms.yaml  the official symptom list (Stage 1b)
    knowledge/findings/readings.yaml  reading-based findings (e.g. measured fever)
    knowledge/conditions/<id>.yaml    one file per condition

The checker (validate_*) refuses the knowledge base if any rule is broken.
The most important rules (docs/DECISIONS.md D14):
  1. No invented facts: every fact (finding, risk factor, red flag, test)
     names a registered source AND where in it ("where").
  2. Licences are checked before content is copied: a source may only be
     used once its licence status is "permitted".
  3. Every entry has a status; a reviewed or approved entry must say who
     reviewed it (with registration number), when, and when it is due again.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml

from ..intake.catalogue import STATUSES, load_catalogue
from ..paths import KNOWLEDGE_DIR

ID_FORMAT = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SOURCE_ID_FORMAT = re.compile(r"^SRC-[A-Z0-9]+(-[A-Z0-9]+)*$")
ICD10_FORMAT = re.compile(r"^[A-Z][0-9]{2}(\.[0-9A-Z]{1,2})?$")

LICENCE_STATUSES = ("unchecked", "permitted", "restricted", "refused")
STRENGTHS = ("strong", "moderate", "weak", "against")
CATEGORIES = ("infection",)   # first clinical area: fever and infections (D17)
AGE_GROUPS = ("all", "adults", "children")  # who the source section is written for
READING_MEASUREMENTS = (
    "bp_systolic", "bp_diastolic", "pulse", "temperature_c", "blood_sugar_mmol",
    "oxygen_pct", "weight_kg", "respiratory_rate", "consciousness",
)
OPERATORS = (">=", "<=", ">", "<", "==", "!=")

SOURCE_KEYS = {"id", "title", "publisher", "edition", "year", "url", "citation",
               "licence", "notes"}
SOURCE_REQUIRED = ("id", "title", "publisher", "year", "url", "licence")
LICENCE_KEYS = {"status", "checked_on", "checked_by", "terms", "notes"}

CONDITION_KEYS = {"id", "name", "category", "icd10", "must_not_miss", "status", "age_group",
                  "findings", "risk_factors", "red_flags", "investigations",
                  "review", "notes"}
CONDITION_REQUIRED = ("id", "name", "category", "must_not_miss", "status", "findings")
REVIEW_KEYS = {"reviewed_by", "registration", "reviewed_on", "next_review"}

# Each kind of list in a condition: (field naming the item, allowed keys)
FACT_LISTS = {
    "findings": ("finding", {"finding", "strength", "source", "where", "note"}),
    "risk_factors": ("factor", {"factor", "source", "where", "note"}),
    "red_flags": ("finding", {"finding", "source", "where", "note"}),
    "investigations": ("test", {"test", "source", "where", "note"}),
}

READING_KEYS = {"id", "name", "measurement", "operator", "value", "source", "where",
                "status", "note"}


class KnowledgeError(Exception):
    """The knowledge base has mistakes. The message lists all of them."""


# ------------------------------------------------------------ data

@dataclass(frozen=True)
class Source:
    id: str
    title: str
    publisher: str
    year: int
    url: str
    licence_status: str
    edition: str = ""
    licence: dict = field(default_factory=dict)
    notes: str = ""
    citation: str = ""

    def __post_init__(self) -> None:
        lic = dict(self.licence)
        if isinstance(lic.get("checked_on"), date):
            lic["checked_on"] = lic["checked_on"].isoformat()
        object.__setattr__(self, "licence", lic)

    @property
    def usable(self) -> bool:
        return self.licence_status == "permitted"

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "publisher": self.publisher,
                "edition": self.edition, "year": self.year, "url": self.url,
                "citation": self.citation, "licence": dict(self.licence),
                "usable": self.usable, "notes": self.notes}


@dataclass(frozen=True)
class Condition:
    id: str
    name: str
    category: str
    must_not_miss: bool
    status: str
    findings: tuple[dict, ...]
    risk_factors: tuple[dict, ...] = ()
    red_flags: tuple[dict, ...] = ()
    investigations: tuple[dict, ...] = ()
    icd10: Optional[str] = None
    review: Optional[dict] = None
    notes: str = ""
    age_group: str = "all"

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "category": self.category,
                "icd10": self.icd10, "must_not_miss": self.must_not_miss,
                "age_group": self.age_group,
                "status": self.status,
                "findings": [dict(x) for x in self.findings],
                "risk_factors": [dict(x) for x in self.risk_factors],
                "red_flags": [dict(x) for x in self.red_flags],
                "investigations": [dict(x) for x in self.investigations],
                "review": dict(self.review) if self.review else None,
                "notes": self.notes}


@dataclass
class KnowledgeBase:
    version: str
    sources: list[Source]
    conditions: list[Condition]
    readings: list[dict]
    symptom_ids: frozenset[str]
    finding_names: dict[str, str] = field(default_factory=dict)  # id -> plain name

    def source(self, source_id: str) -> Optional[Source]:
        return next((s for s in self.sources if s.id == source_id), None)

    def condition(self, condition_id: str) -> Optional[Condition]:
        return next((c for c in self.conditions if c.id == condition_id), None)

    def to_dict(self) -> dict[str, Any]:
        counts = {s: sum(1 for c in self.conditions if c.status == s) for s in STATUSES}
        return {"version": self.version,
                "counts": {"conditions": len(self.conditions), **counts,
                           "sources": len(self.sources),
                           "usable_sources": sum(1 for s in self.sources if s.usable),
                           "reading_findings": len(self.readings)},
                "sources": [s.to_dict() for s in self.sources],
                "conditions": [c.to_dict() for c in self.conditions],
                "readings": [dict(r) for r in self.readings],
                "finding_names": dict(self.finding_names)}


# ------------------------------------------------------------ checking

def _date(value: Any) -> Optional[date]:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_sources(data: Any) -> list[str]:
    """Mistakes in sources.yaml (empty list = all good)."""
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        return ["sources.yaml must have a 'sources:' list."]
    errors, seen = [], set()
    for n, s in enumerate(data["sources"], start=1):
        where = f"source {n}"
        if not isinstance(s, dict):
            errors.append(f"{where}: must be a set of fields.")
            continue
        sid = s.get("id")
        where = f"source {sid or n}"
        for key in SOURCE_REQUIRED:
            if s.get(key) in (None, ""):
                errors.append(f"{where}: missing '{key}'.")
        for key in sorted(set(s) - SOURCE_KEYS):
            errors.append(f"{where}: unknown field '{key}'.")
        if sid is not None:
            if not isinstance(sid, str) or not SOURCE_ID_FORMAT.match(sid):
                errors.append(f"{where}: id must look like SRC-NAME-2020 (capitals, digits, dashes).")
            elif sid in seen:
                errors.append(f"{where}: id used twice.")
            seen.add(sid)
        if s.get("year") is not None and (not isinstance(s["year"], int)
                                          or not 1900 <= s["year"] <= 2100):
            errors.append(f"{where}: year must be a 4-digit year.")
        if s.get("url") and not str(s["url"]).startswith("https://"):
            errors.append(f"{where}: url must start with https://")
        lic = s.get("licence")
        if lic is None:
            continue
        if not isinstance(lic, dict):
            errors.append(f"{where}: licence must be a set of fields.")
            continue
        for key in sorted(set(lic) - LICENCE_KEYS):
            errors.append(f"{where}: unknown licence field '{key}'.")
        status = lic.get("status")
        if status not in LICENCE_STATUSES:
            errors.append(f"{where}: licence status must be one of {', '.join(LICENCE_STATUSES)}.")
        elif status != "unchecked":
            if _date(lic.get("checked_on")) is None:
                errors.append(f"{where}: a checked licence needs 'checked_on' (a date).")
            if not _text(lic.get("checked_by")):
                errors.append(f"{where}: a checked licence needs 'checked_by' (who decided).")
            if not _text(lic.get("terms")):
                errors.append(f"{where}: a checked licence needs 'terms' (what it allows).")
    return errors


def validate_readings(data: Any, sources: dict[str, Source], symptom_ids: set[str]) -> list[str]:
    """Mistakes in readings.yaml (reading-based findings)."""
    if not isinstance(data, dict) or not isinstance(data.get("readings"), list):
        return ["readings.yaml must have a 'readings:' list (it may be empty: readings: [])."]
    errors, seen = [], set()
    for n, r in enumerate(data["readings"], start=1):
        if not isinstance(r, dict):
            errors.append(f"reading finding {n}: must be a set of fields.")
            continue
        rid = r.get("id")
        where = f"reading finding {rid or n}"
        for key in ("id", "name", "measurement", "operator", "value", "source", "where", "status"):
            if r.get(key) in (None, ""):
                errors.append(f"{where}: missing '{key}'.")
        for key in sorted(set(r) - READING_KEYS):
            errors.append(f"{where}: unknown field '{key}'.")
        if rid is not None:
            if not isinstance(rid, str) or not ID_FORMAT.match(rid):
                errors.append(f"{where}: id must be lower case words joined by '-'.")
            elif rid in seen or rid in symptom_ids:
                errors.append(f"{where}: id already used (by a reading or a symptom).")
            seen.add(rid)
        if r.get("measurement") and r["measurement"] not in READING_MEASUREMENTS:
            errors.append(f"{where}: unknown measurement '{r['measurement']}'.")
        if r.get("operator") and r["operator"] not in OPERATORS:
            errors.append(f"{where}: operator must be one of {' '.join(OPERATORS)}.")
        if r.get("status") and r["status"] not in STATUSES:
            errors.append(f"{where}: status must be one of {', '.join(STATUSES)}.")
        errors += _source_errors(where, r.get("source"), r.get("where"), sources)
    return errors


def _source_errors(where: str, source_id: Any, place: Any, sources: dict[str, Source]) -> list[str]:
    """Rules 1 and 2: a registered source, with a usable licence, and where in it."""
    if source_id in (None, ""):
        return []  # already reported as missing
    src = sources.get(source_id)
    if src is None:
        return [f"{where}: source '{source_id}' is not in the source register."]
    errors = []
    if not src.usable:
        errors.append(f"{where}: source '{source_id}' cannot be used yet - its licence is "
                      f"'{src.licence_status}', not 'permitted'.")
    if not _text(place):
        errors.append(f"{where}: say where in the source this comes from ('where', "
                      "e.g. chapter, section or page).")
    return errors


def validate_condition(data: Any, file_id: str, sources: dict[str, Source],
                       finding_ids: set[str]) -> list[str]:
    """Mistakes in one conditions/<id>.yaml file."""
    where = f"condition {file_id}"
    if not isinstance(data, dict):
        return [f"{where}: the file must be a set of fields."]
    errors = []
    for key in CONDITION_REQUIRED:
        if data.get(key) in (None, ""):
            errors.append(f"{where}: missing '{key}'.")
    for key in sorted(set(data) - CONDITION_KEYS):
        errors.append(f"{where}: unknown field '{key}'.")
    if data.get("id") is not None and data.get("id") != file_id:
        errors.append(f"{where}: id '{data.get('id')}' must match the file name '{file_id}.yaml'.")
    if not ID_FORMAT.match(file_id):
        errors.append(f"{where}: file name must be lower case words joined by '-'.")
    if data.get("category") is not None and data["category"] not in CATEGORIES:
        errors.append(f"{where}: category must be one of {', '.join(CATEGORIES)}.")
    if data.get("age_group") is not None and data["age_group"] not in AGE_GROUPS:
        errors.append(f"{where}: age_group must be one of {', '.join(AGE_GROUPS)}.")
    if data.get("must_not_miss") is not None and not isinstance(data["must_not_miss"], bool):
        errors.append(f"{where}: must_not_miss must be true or false.")
    if data.get("icd10") is not None and not (isinstance(data["icd10"], str)
                                              and ICD10_FORMAT.match(data["icd10"])):
        errors.append(f"{where}: icd10 must look like A15 or A15.0.")
    status = data.get("status")
    if status is not None and status not in STATUSES:
        errors.append(f"{where}: status must be one of {', '.join(STATUSES)}.")

    for list_name, (item_key, allowed) in FACT_LISTS.items():
        items = data.get(list_name, [])
        if items is None:
            items = []
        if not isinstance(items, list):
            errors.append(f"{where}: '{list_name}' must be a list.")
            continue
        if list_name == "findings" and not items and "findings" in data:
            errors.append(f"{where}: needs at least one finding.")
        for n, item in enumerate(items, start=1):
            w = f"{where}, {list_name} {n}"
            if not isinstance(item, dict):
                errors.append(f"{w}: must be a set of fields.")
                continue
            for key in sorted(set(item) - allowed):
                errors.append(f"{w}: unknown field '{key}'.")
            for key in (item_key, "source", "where"):
                if item.get(key) in (None, ""):
                    errors.append(f"{w}: missing '{key}'.")
            if item_key == "finding" and item.get("finding") and item["finding"] not in finding_ids:
                errors.append(f"{w}: '{item['finding']}' is not in the symptom list or "
                              "readings.yaml.")
            if list_name == "findings" and item.get("strength") not in STRENGTHS:
                errors.append(f"{w}: strength must be one of {', '.join(STRENGTHS)}.")
            errors += _source_errors(w, item.get("source"), item.get("where"), sources)

    review = data.get("review")
    if status == "draft":
        if review:
            errors.append(f"{where}: a draft cannot have a review. Change status when reviewed.")
    elif status in ("clinician-reviewed", "approved"):
        if not isinstance(review, dict):
            errors.append(f"{where}: status '{status}' needs a 'review' section.")
        else:
            for key in sorted(set(review) - REVIEW_KEYS):
                errors.append(f"{where}: unknown review field '{key}'.")
            for key in ("reviewed_by", "registration"):
                if not _text(review.get(key)):
                    errors.append(f"{where}: review needs '{key}'.")
            on, due = _date(review.get("reviewed_on")), _date(review.get("next_review"))
            if on is None or due is None:
                errors.append(f"{where}: review needs 'reviewed_on' and 'next_review' dates.")
            elif due <= on:
                errors.append(f"{where}: next_review must be after reviewed_on.")
    return errors


# ------------------------------------------------------------ loading

def _yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise KnowledgeError(f"{path.name}: not valid YAML ({exc}).") from exc


def load_knowledge_base(root: Path = KNOWLEDGE_DIR) -> KnowledgeBase:
    """Load and check everything. Raises KnowledgeError listing ALL mistakes."""
    errors: list[str] = []
    kb_info = _yaml(root / "kb.yaml") or {}
    version = kb_info.get("version") if isinstance(kb_info, dict) else None
    if not _text(version):
        errors.append("kb.yaml: missing 'version'.")

    src_data = _yaml(root / "sources" / "sources.yaml")
    errors += validate_sources(src_data)
    sources = []
    if not errors:
        for s in src_data["sources"]:
            lic = s["licence"]
            sources.append(Source(s["id"], s["title"], s["publisher"], s["year"], s["url"],
                                  lic["status"], str(s.get("edition") or ""), dict(lic),
                                  str(s.get("notes") or "").strip(),
                                  str(s.get("citation") or "").strip()))
    by_id = {s.id: s for s in sources}

    catalogue = load_catalogue(root / "findings" / "symptoms.yaml")
    symptom_ids = {s.id for s in catalogue.symptoms}
    read_data = _yaml(root / "findings" / "readings.yaml")
    errors += validate_readings(read_data, by_id, symptom_ids)
    readings = list(read_data.get("readings") or []) if isinstance(read_data, dict) else []
    finding_ids = symptom_ids | {r.get("id") for r in readings if isinstance(r, dict)}

    conditions, names = [], set()
    for path in sorted((root / "conditions").glob("*.yaml")):
        data = _yaml(path)
        problems = validate_condition(data, path.stem, by_id, finding_ids)
        errors += problems
        if problems:
            continue
        name = data["name"].strip().lower()
        if name in names:
            errors.append(f"condition {path.stem}: name '{data['name']}' used twice.")
        names.add(name)
        conditions.append(Condition(
            data["id"], data["name"], data["category"], data["must_not_miss"], data["status"],
            tuple(data.get("findings") or ()), tuple(data.get("risk_factors") or ()),
            tuple(data.get("red_flags") or ()), tuple(data.get("investigations") or ()),
            data.get("icd10"), data.get("review"), str(data.get("notes") or "").strip(),
            data.get("age_group") or "all"))

    if errors:
        raise KnowledgeError("The knowledge base has mistakes:\n- " + "\n- ".join(errors))
    names = {s.id: s.name for s in catalogue.symptoms}
    names.update({r["id"]: r["name"] for r in readings})
    return KnowledgeBase(version, sources, conditions, readings, frozenset(symptom_ids), names)


@lru_cache(maxsize=1)
def default_knowledge_base() -> KnowledgeBase:
    return load_knowledge_base()
