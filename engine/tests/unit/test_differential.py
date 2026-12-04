"""Tests for possible illnesses (Stage 4a, differential/engine.py).

All patients are made up. Most tests use the real (draft) knowledge base,
so they also show what the engine does with the current illnesses.
"""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from ironclad_engine.api.server import app
from ironclad_engine.differential import engine
from ironclad_engine.differential import find_possibilities
from ironclad_engine.intake import prepare_patient
from ironclad_engine.knowledge.base import KnowledgeError
from ironclad_engine.safety.rules import assess

from .helpers import as_health_worker


def yes(*codes):
    return [{"code": c, "name": c, "present": True} for c in codes]


def no(*codes):
    return [{"code": c, "name": c, "present": False} for c in codes]


def run(**data):
    data.setdefault("age", 35)
    return find_possibilities(prepare_patient(data))


def ids(d):
    return [p.id for p in d.possibilities]


def get(d, cid):
    return next(p for p in d.possibilities if p.id == cid)


class Ranking(unittest.TestCase):
    def test_nothing_entered_means_no_possibilities(self):
        d = run()
        self.assertEqual(d.possibilities, [])
        self.assertTrue(d.kb_version)

    def test_burning_urine_puts_uti_first(self):
        d = run(structured_symptoms=yes("painful-urination", "frequent-urination"))
        self.assertEqual(ids(d)[0], "urinary-tract-infection")

    def test_cough_night_sweats_weight_loss_puts_tb_first(self):
        d = run(structured_symptoms=yes("cough", "night-sweats", "weight-loss"))
        self.assertEqual(ids(d)[0], "pulmonary-tb-adult")

    def test_every_reason_has_its_source_page(self):
        d = run(structured_symptoms=yes("fever", "headache", "chills"))
        for p in d.possibilities:
            for e in [*p.fits, *p.does_not_fit, *p.danger_signs, *p.tests, *p.risk_factors]:
                self.assertTrue(e.source and e.where, p.id)
                self.assertIn("page", e.where)

    def test_output_is_labelled_draft_not_diagnosis(self):
        d = run(structured_symptoms=yes("fever")).to_dict()
        self.assertIn("not a diagnosis", d["note"])
        self.assertIn("DRAFT", d["note"])


class Evidence(unittest.TestCase):
    def test_points_add_up_from_the_strengths(self):
        # Tonsillitis: sore throat strong (+3)
        d = run(structured_symptoms=yes("sore-throat"))
        self.assertEqual(get(d, "tonsillitis-pharyngitis").score, engine.STRONG_POINTS)

    def test_points_away_sign_lowers_the_score(self):
        d = run(structured_symptoms=yes("sore-throat", "cough"))
        t = get(d, "tonsillitis-pharyngitis")
        self.assertEqual(t.score, engine.STRONG_POINTS - engine.AGAINST_POINTS)
        self.assertIn("points away", t.does_not_fit[0].text)

    def test_strong_sign_answered_no_does_not_fit(self):
        d = run(structured_symptoms=yes("fever") + no("cough"))
        tb = get(d, "pulmonary-tb-adult")
        self.assertIn("Cough: answered No", [e.text for e in tb.does_not_fit])

    def test_unanswered_signs_become_questions(self):
        d = run(structured_symptoms=yes("cough"))
        self.assertIn("Night sweats", get(d, "pulmonary-tb-adult").ask_about)

    def test_danger_sign_lists_that_illness_first(self):
        d = run(structured_symptoms=yes("fever", "cough"),
                readings={"bp_systolic": 85, "bp_diastolic": 50, "respiratory_rate": 32})
        first = d.possibilities[0]
        self.assertEqual(first.id, "pneumonia-adult")
        self.assertEqual(len(first.danger_signs), 3)
        self.assertIn("measured 32", " ".join(e.text for e in first.danger_signs))

    def test_unmeasured_reading_is_asked_for_by_name(self):
        d = run(structured_symptoms=yes("fever", "cough"))
        self.assertIn("Blood pressure", get(d, "pneumonia-adult").measure)

    def test_impossible_reading_is_ignored(self):
        d = run(structured_symptoms=yes("fever"), readings={"temperature_c": 99})
        uti = [p for p in d.possibilities if p.id == "urinary-tract-infection"]
        self.assertEqual(uti, [])  # 99 °C is not counted as "38 or higher"

    def test_measured_fever_counts(self):
        d = run(readings={"temperature_c": 38.4})
        self.assertIn("urinary-tract-infection", ids(d))


class TypedText(unittest.TestCase):
    def test_typed_symptoms_are_understood(self):
        d = run(symptoms="sore throat, fever")
        self.assertIn("tonsillitis-pharyngitis", ids(d))

    def test_typed_no_means_absent(self):
        d = run(symptoms="fever, no cough")
        tb = get(d, "pulmonary-tb-adult")
        self.assertIn("Cough: answered No", [e.text for e in tb.does_not_fit])

    def test_yes_wins_over_no(self):
        p = prepare_patient({"symptoms": "no cough",
                             "structured_symptoms": yes("cough")})
        self.assertTrue(engine.symptom_answers(p)["cough"])


class WhoItAppliesTo(unittest.TestCase):
    def test_adult_only_illnesses_skipped_for_children(self):
        d = run(age=6, structured_symptoms=yes("cough", "fever"))
        self.assertNotIn("pneumonia-adult", ids(d))
        self.assertTrue(any("Pneumonia" in x for x in d.not_considered))

    def test_unknown_age_keeps_everything(self):
        d = find_possibilities(prepare_patient({"structured_symptoms": yes("cough")}))
        self.assertIn("pneumonia-adult", ids(d))


class Safety(unittest.TestCase):
    def test_broken_knowledge_base_gives_a_message_not_a_crash(self):
        with patch.object(engine, "default_knowledge_base",
                          side_effect=KnowledgeError("test mistake")):
            d = find_possibilities(prepare_patient({"symptoms": "fever"}))
        self.assertIn("could not be loaded", d.error)
        self.assertEqual(d.possibilities, [])

    def test_does_not_change_the_safety_level(self):
        data = {"age": 35, "structured_symptoms": yes("fever", "cough"),
                "readings": {"temperature_c": 38.5}}
        before = assess(prepare_patient(data)).level
        find_possibilities(prepare_patient(data))
        self.assertEqual(assess(prepare_patient(data)).level, before)


class HealthWorkerPage(unittest.TestCase):
    def setUp(self):
        as_health_worker(self)

    def test_clinic_check_includes_possibilities(self):
        res = TestClient(app).post("/api/check", json={
            "age": 30, "structured_symptoms": yes("painful-urination"), "use_ai": False})
        self.assertEqual(res.status_code, 200)
        d = res.json()["possibilities"]
        self.assertEqual(d["possibilities"][0]["id"], "urinary-tract-infection")


if __name__ == "__main__":
    unittest.main()
