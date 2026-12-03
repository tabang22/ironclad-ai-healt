"""Tests for the richer patient record (Stage 1a).

Covers: old files still load, new fields are read and checked, typing
mistakes are refused, structured symptoms reach the safety rules, and
the text for Claude includes the new information but never the file
number.
"""
import unittest

from fastapi.testclient import TestClient

from ironclad_engine.ai.assistant import build_user_message
from ironclad_engine.api.server import app
from ironclad_engine.models.patient import (
    Condition, Medication, load_patient, patient_from_dict, to_prompt_text,
)
from ironclad_engine.paths import EXAMPLES_DIR
from ironclad_engine.safety.rules import RULES_VERSION, assess

from .helpers import as_health_worker


def make(**kw):
    readings = kw.pop("readings", {})
    return patient_from_dict({"age": 45, "sex": "M", **kw, "readings": readings})


class TestOldFormatStillWorks(unittest.TestCase):
    def test_plain_text_lists_become_structured(self):
        p = make(conditions=["hypertension", "COPD"], medicines="amlodipine, aspirin")
        self.assertEqual(p.conditions[0], Condition(name="hypertension"))
        self.assertEqual(p.condition_names, ["hypertension", "COPD"])
        self.assertEqual(p.medicines[1], Medication(name="aspirin"))
        self.assertEqual(p.medicine_names, ["amlodipine", "aspirin"])

    def test_new_fields_default_to_empty(self):
        p = make()
        self.assertEqual(p.structured_symptoms, [])
        self.assertEqual(p.exam_findings, [])
        self.assertEqual(p.allergies, [])
        self.assertFalse(p.no_known_allergies)
        self.assertIsNone(p.readings.respiratory_rate)
        self.assertIsNone(p.readings.consciousness)

    def test_copd_note_still_found_in_structured_conditions(self):
        a = assess(make(readings={"oxygen_pct": 88},
                        conditions=[{"name": "COPD", "since_year": 2015}]))
        self.assertTrue(any("COPD" in r for r in a.reasons))


class TestNewFields(unittest.TestCase):
    def test_example_file_loads(self):
        p = load_patient(EXAMPLES_DIR / "structured_abdominal_pain.json")
        self.assertEqual(p.readings.respiratory_rate, 20)
        self.assertEqual(p.readings.consciousness, "alert")
        self.assertFalse(p.readings.on_oxygen)
        self.assertEqual(len(p.structured_symptoms), 5)
        pain = p.structured_symptoms[0]
        self.assertEqual((pain.name, pain.site, pain.severity, pain.duration_days),
                         ("abdominal pain", "lower right", "severe", 1))
        self.assertFalse(p.structured_symptoms[4].present)  # no blood in stool
        self.assertEqual(p.exam_findings[0].site, "lower right abdomen")
        self.assertEqual(p.allergies[0].substance, "penicillin")
        self.assertEqual(p.conditions[0].since_year, 2010)
        self.assertEqual(p.risk_factors, ["recent travel"])

    def test_choices_ignore_capitals(self):
        p = make(readings={"consciousness": " Voice "},
                 structured_symptoms=[{"name": "cough", "severity": "MILD"}])
        self.assertEqual(p.readings.consciousness, "voice")
        self.assertEqual(p.structured_symptoms[0].severity, "mild")

    def test_plain_text_symptoms_and_allergies(self):
        p = make(structured_symptoms=["cough", "fever"], allergies=["sulfa"])
        self.assertEqual([s.name for s in p.structured_symptoms], ["cough", "fever"])
        self.assertTrue(all(s.present for s in p.structured_symptoms))
        self.assertEqual(p.allergies[0].severity, "unknown")

    def test_present_accepts_yes_no(self):
        p = make(structured_symptoms=[{"name": "headache", "present": "no"}])
        self.assertFalse(p.structured_symptoms[0].present)


class TestMistakesAreRefused(unittest.TestCase):
    def assertRefused(self, **kw):
        with self.assertRaises(ValueError):
            make(**kw)

    def test_unknown_alertness(self):
        self.assertRefused(readings={"consciousness": "sleepy"})

    def test_unknown_severity(self):
        self.assertRefused(structured_symptoms=[{"name": "pain", "severity": "terrible"}])

    def test_negative_breathing_rate(self):
        self.assertRefused(readings={"respiratory_rate": -4})

    def test_negative_duration(self):
        self.assertRefused(structured_symptoms=[{"name": "cough", "duration_days": -1}])

    def test_misspelt_field(self):
        self.assertRefused(structured_symptoms=[{"name": "pain", "severty": "mild"}])

    def test_item_without_name(self):
        self.assertRefused(structured_symptoms=[{"site": "chest"}])
        self.assertRefused(allergies=[{"reaction": "rash"}])

    def test_allergies_and_no_known_allergies_together(self):
        self.assertRefused(allergies=["penicillin"], no_known_allergies=True)

    def test_api_returns_422_for_bad_input(self):
        as_health_worker(self)
        r = TestClient(app).post("/api/check", json={
            "age": 30, "readings": {"consciousness": "sleepy"}, "use_ai": False})
        self.assertEqual(r.status_code, 422)
        self.assertIn("Alertness", r.json()["detail"])


class TestStructuredInputReachesSafetyRules(unittest.TestCase):
    """A danger sign must be caught however it was entered."""

    def test_rules_version_was_raised(self):
        self.assertEqual(RULES_VERSION, "2026.12-draft4")

    def test_structured_chest_pain_with_empty_text_is_urgent(self):
        a = assess(make(structured_symptoms=[{"name": "chest pain"}]))
        self.assertEqual(a.level, "URGENT")
        self.assertIn("chest pain", a.signs_found)

    def test_site_plus_name_is_understood(self):
        a = assess(make(structured_symptoms=[{"name": "pain", "site": "chest"}]))
        self.assertEqual(a.level, "URGENT")

    def test_absent_symptom_is_not_a_danger_sign(self):
        a = assess(make(structured_symptoms=[{"name": "chest pain", "present": False}]))
        self.assertNotIn("chest pain", a.signs_found)
        self.assertIsNone(a.level)

    def test_exam_finding_is_checked(self):
        a = assess(make(exam_findings=[{"name": "slurred speech"}]))
        self.assertEqual(a.level, "URGENT")
        self.assertIn("trouble speaking", a.signs_found)

    def test_new_confusion_counts_as_confusion(self):
        a = assess(make(readings={"consciousness": "new confusion",
                                  "blood_sugar_mmol": "HI"}))
        self.assertIn("confusion", a.signs_found)
        self.assertEqual(a.level, "URGENT")

    def test_unresponsive_counts_as_very_drowsy(self):
        a = assess(make(readings={"consciousness": "unresponsive",
                                  "blood_sugar_mmol": 20}))
        self.assertIn("very drowsy", a.signs_found)
        self.assertEqual(a.level, "URGENT")

    def test_alert_adds_no_danger_sign(self):
        a = assess(make(readings={"consciousness": "alert"}))
        self.assertEqual(a.signs_found, set())

    def test_free_text_still_works_alongside_structured(self):
        a = assess(make(symptoms="fits this morning",
                        structured_symptoms=[{"name": "cough"}]))
        self.assertIn("fits", a.signs_found)
        self.assertEqual(a.level, "URGENT")


class TestTextForClaude(unittest.TestCase):
    def setUp(self):
        self.p = load_patient(EXAMPLES_DIR / "structured_abdominal_pain.json")
        self.text = to_prompt_text(self.p)

    def test_new_information_included(self):
        for expected in [
            "Breathing rate: 20 breaths/min",
            "Alertness (ACVPU): alert",
            "Receiving extra oxygen: no",
            "lower right abdominal pain (severe, gradual onset, for 1 day)",
            "Asked about and NOT present: blood in stool",
            "Found: lower right abdomen tenderness (on light touch)",
            "Checked and NOT found: rigid abdomen",
            "asthma (since 2010)",
            "salbutamol inhaler (when needed)",
            "penicillin (rash, moderate severity)",
            "Risk factors: recent travel",
        ]:
            self.assertIn(expected, self.text)

    def test_no_known_allergies_is_stated(self):
        self.assertIn("Allergies: none known (patient asked)",
                      to_prompt_text(make(no_known_allergies=True)))
        self.assertIn("Allergies: not given", to_prompt_text(make()))

    def test_hours_for_short_durations(self):
        p = make(structured_symptoms=[{"name": "headache", "duration_days": 0.25}])
        self.assertIn("headache (for 6 hours)", to_prompt_text(p))

    def test_file_number_never_sent(self):
        msg = build_user_message(self.p, assess(self.p))
        self.assertNotIn(self.p.file_number, msg)


if __name__ == "__main__":
    unittest.main()
