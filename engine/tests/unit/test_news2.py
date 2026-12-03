"""Tests for the NEWS2 early-warning score (safety/news2.py) and how it
feeds the safety levels (safety/rules.py)."""
import unittest

from ironclad_engine.models.patient import patient_from_dict
from ironclad_engine.safety import news2
from ironclad_engine.safety.rules import assess

# A healthy adult: every measurement scores 0.
NORMAL = dict(
    age=40, pregnant=False, respiratory_rate=16, oxygen_pct=98, on_oxygen=False,
    bp_systolic=120, pulse=70, consciousness="alert", temperature_c=37.0,
)


def score(**changes):
    return news2.score(**{**NORMAL, **changes})


def points(result, name):
    return next(p["points"] for p in result.parts if p["name"].startswith(name))


class BandEdges(unittest.TestCase):
    """Every edge of every band on the RCP 2017 chart."""

    def check(self, key, name, cases):
        for value, expected in cases:
            with self.subTest(key=key, value=value):
                self.assertEqual(points(score(**{key: value}), name), expected)

    def test_breathing_rate(self):
        self.check("respiratory_rate", "Breathing", [
            (8, 3), (9, 1), (11, 1), (12, 0), (20, 0), (20.5, 2), (21, 2),
            (24, 2), (25, 3), (40, 3)])

    def test_oxygen_scale_1(self):
        self.check("oxygen_pct", "Oxygen", [
            (91, 3), (92, 2), (93, 2), (94, 1), (95, 1), (96, 0), (100, 0)])

    def test_extra_oxygen(self):
        self.check("on_oxygen", "Extra oxygen", [(True, 2), (False, 0)])

    def test_systolic(self):
        self.check("bp_systolic", "Systolic", [
            (90, 3), (91, 2), (100, 2), (101, 1), (110, 1), (111, 0),
            (219, 0), (220, 3)])

    def test_pulse(self):
        self.check("pulse", "Pulse", [
            (40, 3), (41, 1), (50, 1), (51, 0), (90, 0), (91, 1), (110, 1),
            (111, 2), (130, 2), (131, 3)])

    def test_alertness(self):
        self.check("consciousness", "Alertness", [
            ("alert", 0), ("new confusion", 3), ("voice", 3), ("pain", 3),
            ("unresponsive", 3)])

    def test_temperature(self):
        self.check("temperature_c", "Temperature", [
            (35.0, 3), (35.1, 1), (36.0, 1), (36.1, 0), (38.0, 0), (38.1, 1),
            (39.0, 1), (39.1, 2)])


class RiskBands(unittest.TestCase):
    def test_all_normal_is_low(self):
        r = score()
        self.assertEqual((r.total, r.risk, r.complete), (0, "low", True))

    def test_total_4_is_low(self):
        r = score(pulse=111, temperature_c=38.5, oxygen_pct=95)  # 2 + 1 + 1
        self.assertEqual((r.total, r.risk), (4, "low"))

    def test_single_3_is_low_medium(self):
        r = score(consciousness="new confusion")
        self.assertEqual((r.total, r.risk, r.any_single_3), (3, "low-medium", True))

    def test_total_5_is_medium(self):
        r = score(pulse=111, respiratory_rate=22, temperature_c=38.5)  # 2 + 2 + 1
        self.assertEqual((r.total, r.risk), (5, "medium"))

    def test_total_7_is_high(self):
        r = score(pulse=131, respiratory_rate=25, on_oxygen=True)  # 3 + 3 + 2 = 8
        self.assertEqual((r.total, r.risk), (8, "high"))


class MissingReadings(unittest.TestCase):
    def test_missing_reading_is_never_called_low_risk(self):
        r = score(respiratory_rate=None)
        self.assertFalse(r.complete)
        self.assertIsNone(r.risk)
        self.assertIn("breathing rate", r.missing)
        self.assertIn("INCOMPLETE", r.summary())
        self.assertIn("Do not treat this as low risk", r.summary())

    def test_incomplete_but_already_medium(self):
        r = score(respiratory_rate=None, pulse=131, temperature_c=39.5)  # 3 + 2
        self.assertEqual((r.total, r.risk, r.complete), (5, "medium", False))
        self.assertIn("at least 5", r.summary())

    def test_extra_oxygen_unknown_counts_as_missing(self):
        self.assertIn("extra oxygen", score(on_oxygen=None).missing)


class WhoItIsFor(unittest.TestCase):
    def test_not_for_children_under_16(self):
        r = score(age=15)
        self.assertFalse(r.applies)
        self.assertIsNone(r.total)

    def test_16_year_old_is_scored(self):
        self.assertTrue(score(age=16).applies)

    def test_not_for_pregnancy(self):
        r = score(pregnant=True)
        self.assertFalse(r.applies)
        self.assertIn("maternal", r.notes[0])

    def test_unknown_age_is_scored_with_a_note(self):
        r = score(age=None)
        self.assertTrue(r.applies)
        self.assertIn("Age not given", r.notes[0])

    def test_copd_note(self):
        self.assertIn("scale 2", score(has_copd=True).notes[0])


def patient(**readings):
    base = {"respiratory_rate": 16, "oxygen_pct": 98, "on_oxygen": False,
            "bp_systolic": 120, "bp_diastolic": 80, "pulse": 70,
            "consciousness": "alert", "temperature_c": 37.0}
    return patient_from_dict({"age": 45, "sex": "M", "readings": {**base, **readings}})


class SafetyLevels(unittest.TestCase):
    """NEWS2 can only RAISE the safety level, never lower it."""

    def test_normal_adds_nothing(self):
        a = assess(patient())
        self.assertIsNone(a.level)
        self.assertEqual(a.news2.total, 0)
        self.assertEqual(a.to_dict()["news2"]["risk"], "low")

    def test_medium_score_is_urgent(self):
        # Each reading alone is below the old fixed limits, so before NEWS2
        # this patient would NOT have been flagged.
        a = assess(patient(pulse=115, respiratory_rate=22, temperature_c=38.5))
        self.assertEqual(a.level, "URGENT")
        self.assertTrue(any("NEWS2 score 5" in x for x in a.reasons))

    def test_single_3_is_priority(self):
        a = assess(patient(respiratory_rate=26))
        self.assertEqual(a.level, "PRIORITY")
        self.assertTrue(any("breathing rate" in x for x in a.reasons))

    def test_does_not_lower_existing_urgent(self):
        a = assess(patient(oxygen_pct=88))  # old rule: oxygen under 92 -> URGENT
        self.assertEqual(a.level, "URGENT")

    def test_impossible_breathing_rate_is_rejected_not_scored(self):
        a = assess(patient(respiratory_rate=150))
        self.assertTrue(any("Breathing rate" in x for x in a.reading_problems))
        self.assertIn("breathing rate", a.news2.missing)

    def test_shown_in_text_for_the_ai(self):
        a = assess(patient(pulse=115, respiratory_rate=22, temperature_c=38.5))
        self.assertIn("NEWS2 score 5 (medium risk)", a.to_text())

    def test_child_gets_no_news2_level(self):
        p = patient_from_dict({"age": 8, "readings": {"respiratory_rate": 30}})
        a = assess(p)
        self.assertFalse(a.news2.applies)


if __name__ == "__main__":
    unittest.main()
