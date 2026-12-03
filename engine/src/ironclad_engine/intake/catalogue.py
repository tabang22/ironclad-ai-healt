"""The symptom list ("catalogue"): load it, check it, and look symptoms up.

The list itself is a text file a clinician can read:
    knowledge/findings/symptoms.yaml

This module:
  - loads that file;
  - checks it for mistakes (missing fields, duplicate words, links to
    symptoms that do not exist) - see validate();
  - finds the official symptom for whatever the nurse typed, e.g.
    "tummy ache" -> abdominal-pain - see Catalogue.lookup().
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml

from ..paths import KNOWLEDGE_DIR

CATALOGUE_PATH = KNOWLEDGE_DIR / "findings" / "symptoms.yaml"

DETAILS = ("site", "duration", "severity", "onset")
STATUSES = ("draft", "clinician-reviewed", "approved")
REQUIRED = ("id", "name", "category", "details", "status")
ALLOWED_KEYS = set(REQUIRED) | {"also_called", "site_options", "also_ask_about"}
_ID_FORMAT = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class CatalogueError(Exception):
    """The symptom list file has mistakes. The message lists all of them."""


@dataclass(frozen=True)
class SymptomDef:
    """One entry in the symptom list."""
    id: str
    name: str
    category: str
    details: tuple[str, ...]
    status: str
    also_called: tuple[str, ...] = ()
    site_options: tuple[str, ...] = ()
    also_ask_about: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "name": self.name, "category": self.category,
            "also_called": list(self.also_called), "details": list(self.details),
            "site_options": list(self.site_options),
            "also_ask_about": list(self.also_ask_about), "status": self.status,
        }


def normalise_words(text: str) -> str:
    """Lower case, single spaces, curly apostrophes made straight."""
    return " ".join(str(text).replace("’", "'").lower().split())


@dataclass
class Catalogue:
    version: str
    symptoms: list[SymptomDef]
    _index: dict[str, SymptomDef] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        for s in self.symptoms:
            for word in (s.id, s.name, *s.also_called):
                self._index.setdefault(normalise_words(word), s)
            # "abdominal-pain" typed with a space instead of a dash
            self._index.setdefault(normalise_words(s.id.replace("-", " ")), s)

    def get(self, symptom_id: str) -> Optional[SymptomDef]:
        return next((s for s in self.symptoms if s.id == symptom_id), None)

    def lookup(self, text: str) -> Optional[SymptomDef]:
        """The official symptom for the words typed, or None if not in the list."""
        return self._index.get(normalise_words(text))

    def to_dict(self) -> dict[str, Any]:
        return {"version": self.version, "symptoms": [s.to_dict() for s in self.symptoms]}


# ------------------------------------------------------------- checking

def validate(data: Any) -> list[str]:
    """Return a list of mistakes in the raw file contents (empty = all good)."""
    if not isinstance(data, dict):
        return ["The file must have 'version' and 'symptoms' at the top."]
    errors: list[str] = []
    if not str(data.get("version") or "").strip():
        errors.append("The file needs a 'version'.")
    entries = data.get("symptoms")
    if not isinstance(entries, list) or not entries:
        return errors + ["'symptoms' must be a non-empty list."]

    ids: set[str] = set()
    word_owner: dict[str, str] = {}
    links: list[tuple[str, str]] = []

    for n, e in enumerate(entries, start=1):
        if not isinstance(e, dict):
            errors.append(f"Entry {n} is not a symptom entry.")
            continue
        sid = str(e.get("id") or f"entry {n}")
        where = f"Symptom '{sid}'"
        for key in REQUIRED:
            if not e.get(key):
                errors.append(f"{where}: missing '{key}'.")
        unknown = set(e) - ALLOWED_KEYS
        if unknown:
            errors.append(f"{where}: unknown field(s) {', '.join(sorted(unknown))}.")
        if e.get("id"):
            if not _ID_FORMAT.match(sid):
                errors.append(f"{where}: id must be lower case words joined by '-'.")
            if sid in ids:
                errors.append(f"{where}: id used twice.")
            ids.add(sid)
        if e.get("status") and e["status"] not in STATUSES:
            errors.append(f"{where}: status must be one of {', '.join(STATUSES)}.")

        details = e.get("details") or []
        bad = [d for d in details if d not in DETAILS]
        if bad:
            errors.append(f"{where}: unknown detail(s) {', '.join(map(str, bad))}; "
                          f"allowed: {', '.join(DETAILS)}.")
        if e.get("site_options") and "site" not in details:
            errors.append(f"{where}: has site_options but does not ask for 'site'.")

        # Every word may point to one symptom only, or lookups would be ambiguous.
        for word in [e.get("id"), e.get("name"), *(e.get("also_called") or [])]:
            if not word:
                continue
            key = normalise_words(word)
            owner = word_owner.get(key)
            if owner and owner != sid:
                errors.append(f"{where}: the words '{word}' already belong to '{owner}'.")
            word_owner.setdefault(key, sid)

        for other in e.get("also_ask_about") or []:
            links.append((sid, str(other)))

    for sid, other in links:
        if other == sid:
            errors.append(f"Symptom '{sid}': also_ask_about cannot point to itself.")
        elif other not in ids:
            errors.append(f"Symptom '{sid}': also_ask_about points to unknown symptom '{other}'.")
    return errors


def _build(data: dict[str, Any]) -> Catalogue:
    return Catalogue(
        version=str(data["version"]),
        symptoms=[
            SymptomDef(
                id=e["id"], name=e["name"], category=e["category"],
                details=tuple(e["details"]), status=e["status"],
                also_called=tuple(e.get("also_called") or ()),
                site_options=tuple(e.get("site_options") or ()),
                also_ask_about=tuple(e.get("also_ask_about") or ()),
            )
            for e in data["symptoms"]
        ],
    )


def parse_catalogue(text: str) -> Catalogue:
    """Read catalogue text. Raises CatalogueError listing every mistake."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise CatalogueError(f"The file is not valid YAML: {exc}") from exc
    errors = validate(data)
    if errors:
        raise CatalogueError("Symptom list has mistakes:\n- " + "\n- ".join(errors))
    return _build(data)


def load_catalogue(path: Path = CATALOGUE_PATH) -> Catalogue:
    return parse_catalogue(Path(path).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def default_catalogue() -> Catalogue:
    """The project's symptom list, loaded once and then reused."""
    return load_catalogue()
