"""Tests for the fixed-rule safety check and privacy.

Run from the project folder:  python -m unittest -v
These tests do not call the AI and do not need an API key.
"""
import unittest
from pathlib import Path

from ironclad_engine.ai.assistant import build_user_message
from ironclad_engine.models.patient import load_patient, parse_bp, patient_from_dict
from ironclad_engine.paths import EXAMPLES_DIR
from ironclad_engine.safety.rules import CHILD_NOTE, assess, detect_signs

EXAMPLES = EXAMPLES_DIR


def make(**kw):
    readings = kw.pop("readings", {})
    return patient_from_dict({"age": 45, "sex": "M", **kw, "readings": readings})


class TestSigns(unittest.TestCase):
    def test_finds_signs(self):
        self.assertIn("chest pain", detect_signs("Has chest pain since morning"))
        self.assertIn("fits", detect_signs("had a fit"))
        self.assertIn("trouble breathing", detect_signs("short of breath"))

    def test_negation_ignored(self):
        signs = detect_signs("no chest pain, denies vomiting, headache")
        self.assertNotIn("chest pain", signs)
        self.assertNotIn("vomiting", signs)
        self.assertIn("headache", signs)

    def test_fit_word_boundary(self):
        self.assertNotIn("fits", detect_signs("goes to fitness class"))


class TestAdult(unittest.TestCase):
    def test_normal_no_warning(self):
        a = assess(make(readings={"bp": "120/80", "pulse": 72, "temperature_c": 36.7,
                                  "blood_sugar_mmol": 5.5, "oxygen_pct": 98},
                        symptoms="mild sore throat"))
        self.assertIsNone(a.level)
        self.assertIn("No danger signs", a.to_text())

    def test_severe_bp_with_symptom_is_urgent(self):
        a = assess(make(readings={"bp": "185/110"}, symptoms="very bad headache"))
        self.assertEqual(a.level, "URGENT")

    def test_severe_diastolic_alone_counts(self):
        a = assess(make(readings={"bp": "170/122"}))
        self.assertEqual(a.level, "PRIORITY")

    def test_severe_bp_without_symptom_is_priority(self):
        a = assess(make(readings={"bp": "182/100"}, symptoms="no complaints"))
        self.assertEqual(a.level, "PRIORITY")
        self.assertIn("Recheck BP", a.to_text())

    def test_low_bp_with_dizziness(self):
        a = assess(make(readings={"bp": "85/55"}, symptoms="dizzy when standing"))
        self.assertEqual(a.level, "URGENT")

    def test_low_oxygen(self):
        self.assertEqual(assess(make(readings={"oxygen_pct": 90})).level, "URGENT")

    def test_copd_note(self):
        a = assess(make(readings={"oxygen_pct": 89}, conditions=["COPD"]))
        self.assertIn("COPD", a.to_text())

    def test_pulse_limits(self):
        self.assertEqual(assess(make(readings={"pulse": 135})).level, "URGENT")
        self.assertEqual(assess(make(readings={"pulse": 38})).level, "URGENT")
        self.assertIsNone(assess(make(readings={"pulse": 128})).level)

    def test_fever_with_fast_pulse_is_sepsis(self):
        a = assess(make(readings={"temperature_c": 38.4, "pulse": 112}))
        self.assertEqual(a.level, "URGENT")
        self.assertIn("sepsis", a.to_text())

    def test_fever_alone_not_flagged(self):
        self.assertIsNone(assess(make(readings={"temperature_c": 38.2, "pulse": 88})).level)

    def test_low_sugar(self):
        self.assertEqual(assess(make(readings={"blood_sugar_mmol": 3.2})).level, "URGENT")

    def test_high_sugar_with_vomiting_urgent(self):
        a = assess(make(readings={"blood_sugar_mmol": 22}, symptoms="vomiting"))
        self.assertEqual(a.level, "URGENT")

    def test_high_sugar_alone_priority(self):
        self.assertEqual(assess(make(readings={"blood_sugar_mmol": 18})).level, "PRIORITY")

    def test_meter_hi(self):
        a = assess(make(readings={"blood_sugar_mmol": "HI"}, symptoms="deep breathing"))
        self.assertEqual(a.level, "URGENT")

    def test_danger_symptom_alone(self):
        self.assertEqual(assess(make(symptoms="heavy bleeding")).level, "URGENT")

    def test_urgent_not_downgraded_by_priority(self):
        a = assess(make(readings={"bp": "182/100", "oxygen_pct": 88}))
        self.assertEqual(a.level, "URGENT")


class TestReadingChecks(unittest.TestCase):
    def test_impossible_pulse_ignored(self):
        a = assess(make(readings={"pulse": 500}))
        self.assertTrue(any("Pulse 500" in x for x in a.reading_problems))
        self.assertIsNone(a.level)  # not used to raise an alarm

    def test_mg_dl_hint(self):
        a = assess(make(readings={"blood_sugar_mmol": 180}))
        self.assertTrue(any("mg/dL" in x for x in a.reading_problems))

    def test_diastolic_above_systolic(self):
        a = assess(make(readings={"bp": "80/120"}))
        self.assertTrue(a.reading_problems)
        self.assertIsNone(a.level)

    def test_bad_bp_text(self):
        with self.assertRaises(ValueError):
            parse_bp("150-95")


class TestPregnancy(unittest.TestCase):
    def preg(self, weeks, bp, symptoms=""):
        return assess(patient_from_dict({
            "age": 28, "sex": "F", "pregnant": True, "pregnancy_weeks": weeks,
            "readings": {"bp": bp}, "symptoms": symptoms,
        }))

    def test_severe_any_stage(self):
        self.assertEqual(self.preg(12, "162/100").level, "URGENT")

    def test_raised_with_headache_after_20_weeks(self):
        self.assertEqual(self.preg(30, "145/92", "headache").level, "URGENT")

    def test_raised_alone_after_20_weeks(self):
        self.assertEqual(self.preg(30, "142/88").level, "PRIORITY")

    def test_raised_before_20_weeks_not_flagged(self):
        self.assertIsNone(self.preg(14, "142/88", "headache").level)

    def test_weeks_unknown_applies_limits(self):
        a = self.preg(None, "142/88")
        self.assertEqual(a.level, "PRIORITY")
        self.assertTrue(a.notes)


class TestChild(unittest.TestCase):
    def test_child_note_always(self):
        a = assess(patient_from_dict({"age": 6, "sex": "M", "readings": {}}))
        self.assertIn(CHILD_NOTE, a.notes)

    def test_child_danger_sign(self):
        a = assess(patient_from_dict({"age": 2, "sex": "F", "readings": {},
                                      "symptoms": "vomits everything"}))
        self.assertEqual(a.level, "URGENT")

    def test_adult_pulse_limit_not_used_for_child(self):
        a = assess(patient_from_dict({"age": 1, "sex": "F", "readings": {"pulse": 140}}))
        self.assertIsNone(a.level)


class TestExamples(unittest.TestCase):
    def test_examples(self):
        expected = {
            "urgent_bp_chest_pain.json": "URGENT",
            "pregnant_headache.json": "URGENT",
            "cough_night_sweats.json": None,
            "bad_reading.json": None,
            "child_fits.json": "URGENT",
        }
        for name, level in expected.items():
            with self.subTest(name=name):
                self.assertEqual(assess(load_patient(EXAMPLES / name)).level, level)


class TestPrivacy(unittest.TestCase):
    def test_file_number_not_sent_to_ai(self):
        p = load_patient(EXAMPLES / "urgent_bp_chest_pain.json")
        msg = build_user_message(p, assess(p))
        self.assertNotIn(p.file_number, msg)


if __name__ == "__main__":
    unittest.main()
