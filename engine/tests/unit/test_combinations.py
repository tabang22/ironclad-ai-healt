"""Tests for dangerous combinations (Stage 2b, safety/combinations.py)."""
import unittest

from ironclad_engine.models.patient import patient_from_dict
from ironclad_engine.safety.rules import assess, detect_signs


def check(symptoms="", age=45, structured=None, **readings):
    data = {"age": age, "sex": "M", "symptoms": symptoms, "readings": readings}
    if structured:
        data["structured_symptoms"] = structured
    return assess(patient_from_dict(data))


def pattern(a, key):
    return next((p for p in a.patterns if p.key == key), None)


class NewSigns(unittest.TestCase):
    def test_signs_are_recognised(self):
        signs = detect_signs("fever, stiff neck, rash, coughing up blood, night sweats, "
                             "losing weight, burning when passing urine, shivering")
        for s in ["fever", "stiff neck", "rash", "cough", "coughing blood",
                  "night sweats", "weight loss", "painful urination", "chills"]:
            self.assertIn(s, signs)

    def test_negated_and_hay_fever_ignored(self):
        self.assertNotIn("fever", detect_signs("no fever. hay fever in spring"))
        self.assertNotIn("stiff neck", detect_signs("denies stiff neck"))

    def test_signs_alone_do_not_raise_the_level(self):
        self.assertIsNone(check("cough, rash", temperature_c=37).level)


class Meningitis(unittest.TestCase):
    def test_fever_and_stiff_neck(self):
        a = check("stiff neck", temperature_c=38.6)
        self.assertEqual(a.level, "URGENT")
        reasons = " ".join(a.reasons)
        self.assertIn("Meningitis warning", reasons)
        self.assertIn("could be bacterial meningitis or meningococcal disease", reasons)

    def test_reported_fever_counts(self):
        a = check(structured=["Fever", "Stiff neck"])
        self.assertEqual(pattern(a, "meningitis").level, "URGENT")

    def test_fever_confusion_and_rash(self):
        a = check("rash", temperature_c=38.2, consciousness="new confusion")
        self.assertIsNotNone(pattern(a, "meningitis"))

    def test_stiff_neck_without_fever_is_not_meningitis_pattern(self):
        self.assertIsNone(pattern(check("stiff neck", temperature_c=36.8), "meningitis"))

    def test_child_with_fever_and_stiff_neck(self):
        a = check("stiff neck", age=6, temperature_c=38.5)
        self.assertEqual(a.level, "URGENT")
        self.assertIsNotNone(pattern(a, "meningitis"))
        self.assertIsNone(pattern(a, "qsofa"))  # adult scores not used for children


class QSofa(unittest.TestCase):
    def test_two_of_three_with_infection(self):
        # breathing 22 + systolic 100, with a urine infection: each is
        # below the old single limits.
        a = check("burning when passing urine", respiratory_rate=22,
                  bp_systolic=100, bp_diastolic=60, temperature_c=37.6,
                  consciousness="alert")
        p = pattern(a, "qsofa")
        self.assertEqual((p.level, p.score), ("URGENT", 2))
        self.assertEqual(a.level, "URGENT")

    def test_one_of_three_is_not_enough(self):
        a = check("cough", respiratory_rate=24, bp_systolic=120, bp_diastolic=80,
                  consciousness="alert")
        self.assertIsNone(pattern(a, "qsofa"))

    def test_needs_a_sign_of_infection(self):
        a = check("", respiratory_rate=22, bp_systolic=95, bp_diastolic=60,
                  temperature_c=37.0, consciousness="alert")
        self.assertIsNone(pattern(a, "qsofa"))


class Crb65(unittest.TestCase):
    def test_score_3_is_urgent(self):
        a = check("cough", age=70, temperature_c=38.4, respiratory_rate=32,
                  bp_systolic=120, bp_diastolic=55, consciousness="alert")
        p = pattern(a, "crb65")
        self.assertEqual((p.level, p.score), ("URGENT", 3))

    def test_score_1_is_priority(self):
        a = check("cough", age=70, temperature_c=38.4, respiratory_rate=18,
                  bp_systolic=130, bp_diastolic=80, consciousness="alert")
        p = pattern(a, "crb65")
        self.assertEqual((p.level, p.score), ("PRIORITY", 1))
        self.assertEqual(a.level, "PRIORITY")

    def test_score_0_is_a_finding_only(self):
        a = check("cough", age=30, temperature_c=38.4, respiratory_rate=18,
                  bp_systolic=130, bp_diastolic=80, consciousness="alert")
        p = pattern(a, "crb65")
        self.assertEqual((p.level, p.score), (None, 0))

    def test_missing_readings_say_at_least(self):
        a = check("cough", age=30, temperature_c=38.4)
        p = pattern(a, "crb65")
        self.assertIn("at least", p.name)
        self.assertIn("breathing rate", p.missing)
        self.assertIn("incomplete", p.action)

    def test_no_fever_no_pneumonia_pattern(self):
        self.assertIsNone(pattern(check("cough", temperature_c=37.0), "crb65"))


class TbScreen(unittest.TestCase):
    def test_positive_screen_is_a_finding_not_a_level(self):
        a = check("cough, night sweats, losing weight", temperature_c=37.0)
        p = pattern(a, "tb")
        self.assertEqual(p.found, ["cough", "night sweats", "weight loss"])
        self.assertIsNone(p.level)
        self.assertIsNone(a.level)
        self.assertIn("TB check", a.to_text())
        self.assertIn("tuberculosis", a.to_text())

    def test_no_symptoms_no_screen(self):
        self.assertIsNone(pattern(check("headache", temperature_c=37.0), "tb"))


class ClearLabels(unittest.TestCase):
    """Every pattern names its related infection(s) and how urgent it is."""

    def test_every_pattern_has_infections_urgency_and_action(self):
        cases = [
            check("stiff neck, rash", temperature_c=38.6),
            check("burning when passing urine, cough", respiratory_rate=24, bp_systolic=95,
                  bp_diastolic=60, temperature_c=38.5, consciousness="alert", age=70),
            check("cough, night sweats", age=30, temperature_c=38.4),
        ]
        keys = set()
        for a in cases:
            for d in a.to_dict()["patterns"]:
                keys.add(d["key"])
                self.assertTrue(d["infections"], d["key"])
                self.assertTrue(d["urgency_text"].startswith(d["urgency"]), d["key"])
                self.assertTrue(d["action"], d["key"])
        self.assertEqual(keys, {"meningitis", "qsofa", "crb65", "tb"})

    def test_tb_is_clearly_a_tb_check(self):
        d = next(x for x in check("cough, losing weight").to_dict()["patterns"]
                 if x["key"] == "tb")
        self.assertEqual(d["urgency"], "TB TEST")
        self.assertIn("TB check", d["name"])
        self.assertIn("sputum", d["action"])
        self.assertEqual(d["infections"], ["tuberculosis (TB) of the lungs"])

    def test_sepsis_names_where_the_infection_may_start(self):
        a = check("burning when passing urine", respiratory_rate=22, bp_systolic=100,
                  bp_diastolic=60, consciousness="alert")
        self.assertIn("urine infection", pattern(a, "qsofa").infections[0])
        b = check("chills", respiratory_rate=22, bp_systolic=100, bp_diastolic=60,
                  consciousness="alert")
        self.assertIn("source not yet known", pattern(b, "qsofa").infections[0])

    def test_rash_with_fever_mentions_meningococcal(self):
        a = check("stiff neck, rash", temperature_c=38.6)
        self.assertIn("meningococcal", pattern(a, "meningitis").action)

    def test_most_urgent_first(self):
        a = check("cough, night sweats, stiff neck", age=70, temperature_c=38.6,
                  respiratory_rate=18, bp_systolic=130, bp_diastolic=80, consciousness="alert")
        self.assertEqual([p.urgency for p in a.patterns], ["URGENT", "PRIORITY", "TB TEST"])


class Output(unittest.TestCase):
    def test_patterns_in_result_with_source(self):
        d = check("stiff neck", temperature_c=38.6).to_dict()
        m = next(p for p in d["patterns"] if p["key"] == "meningitis")
        self.assertIn("NICE", m["source"])

    def test_never_lowers_an_urgent_level(self):
        a = check("cough", age=30, temperature_c=38.4, oxygen_pct=85)
        self.assertEqual(a.level, "URGENT")  # low oxygen still wins


if __name__ == "__main__":
    unittest.main()
