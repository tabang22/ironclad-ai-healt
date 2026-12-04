"""Runs the clinical case library (Stage 4b, engine/tests/cases/).

Every case is a MADE-UP patient with the answer we expect. Each case is
its own sub-test, so one failure does not hide the others, and a failure
shows the whole ranking so the reason is easy to see.
"""
import unittest
from pathlib import Path

import yaml

from ironclad_engine.differential import find_possibilities
from ironclad_engine.intake import prepare_patient
from ironclad_engine.knowledge.base import default_knowledge_base
from ironclad_engine.safety.rules import assess

CASES_DIR = Path(__file__).resolve().parents[1] / "cases"
CASE_KEYS = {"id", "title", "based_on", "status", "patient", "expect"}
EXPECT_KEYS = {"safety_level", "first", "includes", "excludes", "not_first",
               "danger_signs_for", "no_possibilities"}
LEVELS = {"URGENT", "PRIORITY", "NONE"}


def load_cases():
    cases = []
    for path in sorted(CASES_DIR.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        cases.append((path.stem, data))
    return cases


def ranking(d):
    return "\n".join(f"  {i}. {p.id} (points {p.score}, danger signs {len(p.danger_signs)})"
                     for i, p in enumerate(d.possibilities, start=1)) or "  (none)"


class CaseLibraryIsWellFormed(unittest.TestCase):
    def test_there_are_cases(self):
        self.assertGreaterEqual(len(load_cases()), 10)

    def test_every_case_is_complete_and_points_to_real_illnesses(self):
        known = {c.id for c in default_knowledge_base().conditions}
        for stem, data in load_cases():
            with self.subTest(case=stem):
                self.assertEqual(set(data) - CASE_KEYS, set())
                self.assertEqual(data["id"], stem, "id must match the file name")
                for key in ("title", "based_on", "patient", "expect"):
                    self.assertTrue(data.get(key), f"missing {key}")
                self.assertIn(data["status"], {"draft", "clinician-reviewed"})
                exp = data["expect"]
                self.assertEqual(set(exp) - EXPECT_KEYS, set())
                if "safety_level" in exp:
                    self.assertIn(exp["safety_level"], LEVELS)
                named = [exp.get("first")] if exp.get("first") else []
                for key in ("includes", "excludes", "not_first", "danger_signs_for"):
                    named += exp.get(key, [])
                for cid in named:
                    self.assertIn(cid, known, f"unknown illness '{cid}'")

    def test_no_real_patient_details(self):
        for stem, data in load_cases():
            p = data["patient"]
            with self.subTest(case=stem):
                for key in ("name", "id_number", "file_number"):
                    self.assertNotIn(key, p)


class CaseLibraryAnswers(unittest.TestCase):
    def test_every_case_gives_the_expected_answer(self):
        for stem, data in load_cases():
            with self.subTest(case=stem):
                patient = prepare_patient(data["patient"])
                d = find_possibilities(patient)
                level = assess(patient).level or "NONE"
                exp = data["expect"]
                got = [p.id for p in d.possibilities]
                why = f"\n{stem}: {data['title']}\nRanking now:\n{ranking(d)}\nSafety level: {level}"

                self.assertIsNone(d.error, why)
                if "safety_level" in exp:
                    self.assertEqual(level, exp["safety_level"], why)
                if "first" in exp:
                    self.assertTrue(got and got[0] == exp["first"], why)
                for cid in exp.get("includes", []):
                    self.assertIn(cid, got, why)
                for cid in exp.get("excludes", []):
                    self.assertNotIn(cid, got, why)
                for cid in exp.get("not_first", []):
                    self.assertFalse(got and got[0] == cid, why)
                for cid in exp.get("danger_signs_for", []):
                    match = [p for p in d.possibilities if p.id == cid]
                    self.assertTrue(match and match[0].danger_signs, why)
                if exp.get("no_possibilities"):
                    self.assertEqual(got, [], why)


if __name__ == "__main__":
    unittest.main()
