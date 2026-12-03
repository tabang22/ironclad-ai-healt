"""Tests for changes over time (Stage 2c, trends/changes.py)."""
import unittest
from datetime import datetime, timedelta, timezone

from ironclad_engine.models.patient import patient_from_dict
from ironclad_engine.safety.rules import assess

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
NORMAL = {"respiratory_rate": 16, "oxygen_pct": 97, "on_oxygen": False,
          "bp_systolic": 120, "bp_diastolic": 80, "pulse": 70,
          "consciousness": "alert", "temperature_c": 37.0}


def visit(days_ago, **readings):
    row = {"recorded_at": (NOW - timedelta(days=days_ago)).isoformat(),
           "age_years": 45, "pregnant": None, **NORMAL}
    row.update(readings)
    return row


def check(history, symptoms="", **readings):
    p = patient_from_dict({"age": 45, "sex": "M", "symptoms": symptoms,
                           "readings": {**NORMAL, **readings}})
    return assess(p, history=history, now=NOW)


def change(a, key):
    return next((c for c in a.changes if c.key == key), None)


class Oxygen(unittest.TestCase):
    def test_fall_of_3_is_priority(self):
        a = check([visit(2, oxygen_pct=97)], oxygen_pct=94)
        c = change(a, "oxygen_drop")
        self.assertEqual(c.level, "PRIORITY")
        self.assertIn("from 97% to 94%", c.text)
        self.assertEqual(a.level, "PRIORITY")

    def test_fall_of_2_is_not_flagged(self):
        self.assertIsNone(change(check([visit(2, oxygen_pct=97)], oxygen_pct=95), "oxygen_drop"))

    def test_compares_with_the_latest_check(self):
        a = check([visit(10, oxygen_pct=99), visit(1, oxygen_pct=95)], oxygen_pct=94)
        self.assertIsNone(change(a, "oxygen_drop"))

    def test_not_compared_when_extra_oxygen_changed(self):
        a = check([visit(2, oxygen_pct=97, on_oxygen=True)], oxygen_pct=93)
        self.assertIsNone(change(a, "oxygen_drop"))

    def test_old_check_is_too_old(self):
        self.assertIsNone(change(check([visit(45, oxygen_pct=99)], oxygen_pct=95), "oxygen_drop"))

    def test_impossible_earlier_reading_ignored(self):
        self.assertIsNone(change(check([visit(2, oxygen_pct=150)], oxygen_pct=95), "oxygen_drop"))


class News2Rise(unittest.TestCase):
    def test_rise_of_2_is_priority(self):
        # earlier 0; now pulse 95 (1) + temp 38.5 (1) = 2
        a = check([visit(3)], pulse=95, temperature_c=38.5)
        c = change(a, "news2_rise")
        self.assertIn("rose from 0 to 2", c.text)
        self.assertEqual(c.level, "PRIORITY")

    def test_rise_of_1_is_not_flagged(self):
        self.assertIsNone(change(check([visit(3)], pulse=95), "news2_rise"))

    def test_earlier_incomplete_score_is_not_used(self):
        a = check([visit(3, respiratory_rate=None)], pulse=95, temperature_c=38.5)
        self.assertIsNone(change(a, "news2_rise"))


class Weight(unittest.TestCase):
    def test_more_than_5_percent_in_6_months(self):
        a = check([visit(120, weight_kg=70), visit(30, weight_kg=68)], weight_kg=65)
        c = change(a, "weight_loss")
        self.assertIsNone(c.level)  # finding only
        self.assertIn("from 70 kg", c.text)  # compared with the highest weight

    def test_weight_loss_feeds_the_tb_check(self):
        a = check([visit(60, weight_kg=70)], symptoms="cough", weight_kg=64)
        tb = next(p for p in a.patterns if p.key == "tb")
        self.assertIn("weight loss", tb.found)

    def test_5_percent_or_less_not_flagged(self):
        self.assertIsNone(change(check([visit(60, weight_kg=70)], weight_kg=66.5), "weight_loss"))

    def test_older_than_6_months_not_used(self):
        self.assertIsNone(change(check([visit(200, weight_kg=80)], weight_kg=65), "weight_loss"))


class Fever(unittest.TestCase):
    def test_fever_three_checks_in_a_row(self):
        a = check([visit(1, temperature_c=38.4), visit(3, temperature_c=38.9),
                   visit(6, temperature_c=37.0)], temperature_c=38.2)
        c = change(a, "fever_repeat")
        self.assertIn("3 checks in a row", c.text)
        self.assertIsNone(c.level)

    def test_no_fever_now_no_streak(self):
        self.assertIsNone(change(check([visit(1, temperature_c=38.4)]), "fever_repeat"))


class General(unittest.TestCase):
    def test_no_history_no_changes(self):
        self.assertEqual(check(None).changes, [])
        self.assertEqual(check([]).changes, [])

    def test_never_lowers_urgent(self):
        a = check([visit(2, oxygen_pct=97)], oxygen_pct=88)
        self.assertEqual(a.level, "URGENT")
        self.assertIsNotNone(change(a, "oxygen_drop"))

    def test_in_result_and_text_for_ai(self):
        a = check([visit(60, weight_kg=70)], weight_kg=64)
        self.assertEqual(a.to_dict()["changes"][0]["key"], "weight_loss")
        self.assertIn("GLIM", a.to_dict()["changes"][0]["source"])
        self.assertIn("Weight fell", a.to_text())

    def test_bad_dates_and_future_visits_ignored(self):
        bad = {"recorded_at": "not a date", "oxygen_pct": 99}
        future = visit(-2, oxygen_pct=99)
        self.assertEqual(check([bad, future], oxygen_pct=90).changes, [])


if __name__ == "__main__":
    unittest.main()
