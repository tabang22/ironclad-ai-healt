"""Stage 1 - intake: turning what was entered into clean, structured data.

prepare_patient() is the front door for every patient record the
engine receives (web page, patient app, command line). It:
  1. reads and checks the record (models.patient.patient_from_dict);
  2. matches each structured symptom to the official symptom list
     (knowledge/findings/symptoms.yaml), e.g. "tummy ache" becomes
     "Abdominal pain" with code "abdominal-pain". The original words are
     kept in `entered_as`, so the safety rules still see them.

Symptoms that are not in the list are kept exactly as entered (no
code). Nothing is ever thrown away.
"""
from __future__ import annotations

from typing import Any, Optional

from ..models.patient import Patient, patient_from_dict
from .catalogue import Catalogue, default_catalogue, normalise_words


def apply_catalogue(patient: Patient, catalogue: Optional[Catalogue] = None) -> Patient:
    """Give each structured symptom its official name and code, where known.

    Raises ValueError if a symptom carries a code that is not in the list.
    """
    catalogue = catalogue or default_catalogue()
    for s in patient.structured_symptoms:
        if s.code:
            match = catalogue.get(s.code)
            if match is None:
                raise ValueError(f"Unknown symptom code: {s.code!r}")
        else:
            match = catalogue.lookup(s.name)
            if match is None and s.site:  # e.g. name "pain", site "chest"
                combined = f"{s.site} {s.name}"
                match = catalogue.lookup(combined)
                if match is not None:
                    # The site is now part of the name ("Chest pain").
                    s.entered_as = s.entered_as or combined
                    s.site = None
        if match is None:
            continue
        if normalise_words(s.name) != normalise_words(match.name) and not s.entered_as:
            s.entered_as = s.name
        s.name = match.name
        s.code = match.id
    return patient


def prepare_patient(data: dict[str, Any], catalogue: Optional[Catalogue] = None) -> Patient:
    """Read a patient record and match its symptoms to the symptom list."""
    return apply_catalogue(patient_from_dict(data), catalogue)
