"""Tests for the symptom list (Stage 1b).

Covers: the real list passes its own checks, words are matched to the
right official symptom, the checker catches each kind of mistake, and
matching never hides a danger sign from the safety rules.
"""
import unittest

from fastapi.testclient import TestClient

from ironclad_engine.api.server import app
from ironclad_engine.intake import apply_catalogue, prepare_patient
from ironclad_engine.intake.catalogue import (
    CATALOGUE_PATH, CatalogueError, default_catalogue, parse_catalogue, validate,
)
from ironclad_engine.models.patient import load_patient, to_prompt_text
from ironclad_engine.paths import EXAMPLES_DIR
from ironclad_engine.safety.rules import assess

import yaml

from .helpers import as_health_worker


def entry(**kw):
    base = {"id": "cough", "name": "Cough", "category": "respiratory",
            "details": ["duration"], "status": "draft"}
    base.update(kw)
    return base


def check(*entries):
    return validate({"version": "test", "symptoms": list(entries)})


class TestRealList(unittest.TestCase):
    def test_real_list_has_no_mistakes(self):
        data = yaml.safe_load(CATALOGUE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(validate(data), [])

    def test_real_list_size_and_status(self):
        c = default_catalogue()
        self.assertGreaterEqual(len(c.symptoms), 15)
        # Nothing may claim to be reviewed until a clinician has done it.
        self.assertTrue(all(s.status == "draft" for s in c.symptoms))

    def test_infection_symptoms_present(self):
        c = default_catalogue()
        for sid in ["fever", "chills", "night-sweats", "cough", "shortness-of-breath",
                    "diarrhoea", "vomiting", "abdominal-pain", "painful-urination",
                    "stiff-neck", "rash"]:
            self.assertIsNotNone(c.get(sid), sid)


class TestLookup(unittest.TestCase):
    def setUp(self):
        self.c = default_catalogue()

    def test_official_name_other_words_and_id(self):
        for words, expected in [
            ("Abdominal pain", "abdominal-pain"),
            ("tummy ache", "abdominal-pain"),
            ("  STOMACH   ache ", "abdominal-pain"),
            ("runny tummy", "diarrhoea"),
            ("can’t breathe", "shortness-of-breath"),  # curly apostrophe
            ("night-sweats", "night-sweats"),
            ("night sweats", "night-sweats"),
        ]:
            self.assertEqual(self.c.lookup(words).id, expected, words)

    def test_unknown_words(self):
        self.assertIsNone(self.c.lookup("itchy elbow"))


class TestCheckerCatchesMistakes(unittest.TestCase):
    def assertMistake(self, errors, words):
        self.assertTrue(any(words in e for e in errors), errors)

    def test_good_entry_passes(self):
        self.assertEqual(check(entry()), [])

    def test_missing_field(self):
        self.assertMistake(check(entry(name="")), "missing 'name'")

    def test_bad_id(self):
        self.assertMistake(check(entry(id="Bad Id")), "lower case")

    def test_id_used_twice(self):
        self.assertMistake(check(entry(), entry(name="Cough again")), "id used twice")

    def test_same_words_for_two_symptoms(self):
        errors = check(entry(also_called=["hacking"]),
                       entry(id="wheeze", name="Wheeze", also_called=["Hacking"]))
        self.assertMistake(errors, "already belong to 'cough'")

    def test_link_to_unknown_symptom(self):
        self.assertMistake(check(entry(also_ask_about=["fever"])), "unknown symptom 'fever'")

    def test_link_to_itself(self):
        self.assertMistake(check(entry(also_ask_about=["cough"])), "cannot point to itself")

    def test_unknown_detail_status_and_field(self):
        errors = check(entry(details=["colour"], status="done", colour="red"))
        self.assertMistake(errors, "unknown detail(s) colour")
        self.assertMistake(errors, "status must be one of")
        self.assertMistake(errors, "unknown field(s) colour")

    def test_site_options_without_site(self):
        self.assertMistake(check(entry(site_options=["left"])), "does not ask for 'site'")

    def test_parse_refuses_bad_file(self):
        with self.assertRaises(CatalogueError):
            parse_catalogue("version: x\nsymptoms: []\n")
        with self.assertRaises(CatalogueError):
            parse_catalogue("symptoms: [unclosed")


class TestMatchingPatients(unittest.TestCase):
    def test_lay_words_become_official(self):
        p = prepare_patient({"structured_symptoms": [
            {"name": "tummy ache", "site": "lower right"}, "runny tummy"]})
        pain, diarrhoea = p.structured_symptoms
        self.assertEqual((pain.code, pain.name, pain.entered_as, pain.site),
                         ("abdominal-pain", "Abdominal pain", "tummy ache", "lower right"))
        self.assertEqual((diarrhoea.code, diarrhoea.entered_as), ("diarrhoea", "runny tummy"))

    def test_capitals_only_are_not_recorded_as_different(self):
        p = prepare_patient({"structured_symptoms": ["fever"]})
        self.assertEqual(p.structured_symptoms[0].name, "Fever")
        self.assertIsNone(p.structured_symptoms[0].entered_as)

    def test_site_plus_name(self):
        s = prepare_patient({"structured_symptoms": [
            {"name": "pain", "site": "chest"}]}).structured_symptoms[0]
        self.assertEqual((s.code, s.name, s.site, s.entered_as),
                         ("chest-pain", "Chest pain", None, "chest pain"))

    def test_code_given_directly(self):
        s = prepare_patient({"structured_symptoms": [
            {"name": "x", "code": "cough"}]}).structured_symptoms[0]
        self.assertEqual((s.name, s.entered_as), ("Cough", "x"))

    def test_unknown_code_refused(self):
        with self.assertRaises(ValueError):
            prepare_patient({"structured_symptoms": [{"name": "x", "code": "made-up"}]})

    def test_symptom_not_in_list_is_kept(self):
        s = prepare_patient({"structured_symptoms": ["itchy elbow"]}).structured_symptoms[0]
        self.assertEqual((s.name, s.code), ("itchy elbow", None))

    def test_example_patient_gets_codes(self):
        p = apply_catalogue(load_patient(EXAMPLES_DIR / "structured_abdominal_pain.json"))
        self.assertEqual([s.code for s in p.structured_symptoms],
                         ["abdominal-pain", "vomiting", "diarrhoea", "fever", "blood-in-stool"])
        self.assertIn("lower right Abdominal pain", to_prompt_text(p))


class TestDangerSignsSurviveMatching(unittest.TestCase):
    """Renaming a symptom must never hide a danger sign from the rules."""

    def test_cant_breathe_still_urgent(self):
        p = prepare_patient({"age": 40, "structured_symptoms": ["can't breathe"]})
        self.assertEqual(p.structured_symptoms[0].code, "shortness-of-breath")
        a = assess(p)
        self.assertIn("trouble breathing", a.signs_found)
        self.assertEqual(a.level, "URGENT")

    def test_chest_tightness_still_urgent(self):
        a = assess(prepare_patient({"age": 50, "structured_symptoms": ["chest tightness"]}))
        self.assertEqual(a.level, "URGENT")

    def test_original_words_kept_for_rules(self):
        p = prepare_patient({"age": 30, "structured_symptoms": ["throwing up"]})
        text = p.symptom_text()
        self.assertIn("Vomiting", text)
        self.assertIn("throwing up", text)


class TestApi(unittest.TestCase):
    def setUp(self):
        as_health_worker(self)
        self.client = TestClient(app)

    def test_symptom_list_endpoint(self):
        r = self.client.get("/api/symptoms")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        ids = [s["id"] for s in body["symptoms"]]
        self.assertIn("fever", ids)
        self.assertTrue(body["version"])

    def test_check_matches_symptoms(self):
        r = self.client.post("/api/check", json={
            "age": 40, "structured_symptoms": ["can't breathe"], "use_ai": False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["safety"]["level"], "URGENT")

    def test_check_refuses_unknown_code(self):
        r = self.client.post("/api/check", json={
            "structured_symptoms": [{"name": "x", "code": "made-up"}], "use_ai": False})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
