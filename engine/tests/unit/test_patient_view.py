"""Tests for what a patient sees after a safety check (decision D34).
All patients are made up."""
import json
import unittest

from ironclad_engine.differential import find_possibilities
from ironclad_engine.differential.engine import Differential
from ironclad_engine.intake import prepare_patient
from ironclad_engine.knowledge.base import default_knowledge_base
from ironclad_engine.patient_view import guide as pv
from ironclad_engine.safety.rules import assess


def view(data):
    p = prepare_patient(data)
    return pv.patient_guide(assess(p), find_possibilities(p), p.age)


def yes(*codes):
    return [{"code": c, "name": c, "present": True} for c in codes]


class EveryIllnessHasADoctorType(unittest.TestCase):
    def test_every_condition_in_the_knowledge_base_has_a_specialist_type(self):
        ids = {c.id for c in default_knowledge_base().conditions}
        self.assertEqual(ids - set(pv.CONDITION_SPECIALISTS), set(),
                         "Add these to patient_view/guide.py CONDITION_SPECIALISTS")

    def test_every_danger_combination_has_a_specialist_type(self):
        for key in ("meningitis", "qsofa", "crb65", "tb"):
            self.assertIn(key, pv.PATTERN_SPECIALISTS)

    def test_no_real_doctor_names(self):
        text = json.dumps([pv.CONDITION_SPECIALISTS, pv.PATTERN_SPECIALISTS])
        self.assertNotRegex(text, r"\bDr\.?\s")


class NeverCalmerThanTheLevel(unittest.TestCase):
    def test_urgent_patient_is_told_to_get_help_now_everywhere(self):
        g = view({"age": 30, "readings": {"temperature_c": 38.6}, "symptoms": "stiff neck"})
        self.assertIn("10177", g["where_to_go"])
        for item in g["patterns"] + g["possibilities"]:
            self.assertEqual(item["level"], "URGENT")

    def test_danger_sign_in_an_illness_means_today_at_least(self):
        p = prepare_patient({"age": 30, "structured_symptoms": yes("fever", "confusion")})
        a, d = assess(p), find_possibilities(p)
        g = pv.patient_guide(a, d, p.age)
        with_danger = [x for x in g["possibilities"] if x["danger_signs"]]
        self.assertTrue(with_danger)
        for x in with_danger:
            self.assertIn(x["level"], {"URGENT", "PRIORITY"})

    def test_quiet_patient_gets_clinic_or_gp_advice(self):
        g = view({"age": 30, "structured_symptoms": yes("sore-throat")})
        self.assertIn("clinic", g["where_to_go"])
        names = [x["name"] for x in g["possibilities"]]
        self.assertTrue(names)
        self.assertIn("ENT", g["possibilities"][0]["doctor"])


class ChildrenAndProblems(unittest.TestCase):
    def test_child_gets_a_childrens_doctor_first(self):
        g = view({"age": 8, "structured_symptoms": yes("sore-throat")})
        for x in g["possibilities"]:
            self.assertTrue(x["doctor"].startswith(pv.CHILD_SPECIALIST))

    def test_missing_list_still_returns_the_patterns(self):
        p = prepare_patient({"age": 30, "readings": {"temperature_c": 38.6},
                             "symptoms": "stiff neck"})
        g = pv.patient_guide(assess(p), Differential(kb_version="x", error="broken"), p.age)
        self.assertTrue(g["error"])
        self.assertEqual(g["possibilities"], [])
        self.assertTrue(g["patterns"])

    def test_always_says_not_a_diagnosis(self):
        g = view({"age": 30})
        self.assertIn("not a diagnosis", g["note"])


if __name__ == "__main__":
    unittest.main()
