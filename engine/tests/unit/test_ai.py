"""Tests for the AI helper and its automatic checks (Stage 5a).

A PRETEND AI (FakeClient) is used: no API key, no internet, no cost.
All patients are made up.
"""
import json
import unittest
from types import SimpleNamespace

from ironclad_engine.ai import assistant
from ironclad_engine.ai.checks import MAX_QUESTIONS, check_answer, problem_with
from ironclad_engine.audit import ai_log
from ironclad_engine.differential import find_possibilities
from ironclad_engine.intake import prepare_patient
from ironclad_engine.safety.rules import assess

PATIENT = {"file_number": "TEST-55", "age": 30,
           "structured_symptoms": [{"code": c, "name": c, "present": True}
                                   for c in ("fever", "chills", "headache")],
           "readings": {"temperature_c": 38.9}}

GOOD = {
    "summary": "Fever with chills and headache. Malaria could be the cause.",
    "about_listed": [{"id": "malaria", "comment": "Fits fever and chills. Ask about travel."},
                     {"id": "typhoid-fever", "comment": "May be possible. Ask about stool."}],
    "other_possibilities": [{"name": "HIV-related illness", "reason": "Common in South Africa."}],
    "questions_to_ask": ["Has the patient been to a malaria area in the last 3 months?"],
    "missing_information": ["Blood pressure, to complete the early-warning score."],
    "extra_warnings": [],
}


class FakeClient:
    """Answers like the real SDK: response.content[...].text holds JSON."""

    def __init__(self, answer=None, stop_reason="end_turn", text=None):
        self.calls = []
        body = text if text is not None else json.dumps(answer)
        response = SimpleNamespace(
            stop_reason=stop_reason, model="claude-opus-5-5",
            content=[SimpleNamespace(type="text", text=body)])
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self._response = response

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return self._response


def run(answer=None, **fake):
    p = prepare_patient(dict(PATIENT))
    a, d = assess(p), find_possibilities(p)
    client = FakeClient(answer, **fake)
    return assistant.try_get_answer(p, a, d, client=client), client


class WhatIsSent(unittest.TestCase):
    def test_request_uses_the_answer_form_and_the_software_results(self):
        (_answer, _err), client = run(GOOD)
        sent = client.calls[0]
        self.assertEqual(sent["model"], "claude-opus-5-5")
        self.assertEqual(sent["output_config"]["format"]["type"], "json_schema")
        self.assertIn("THE SAFETY CHECK IS FINAL", sent["system"])
        text = sent["messages"][0]["content"]
        self.assertIn("SAFETY CHECK", text)
        self.assertIn("POSSIBLE ILLNESSES", text)
        self.assertIn("id=malaria", text)

    def test_file_number_is_never_sent(self):
        (_a, _e), client = run(GOOD)
        self.assertNotIn("TEST-55", json.dumps(client.calls[0]))


class GoodAnswer(unittest.TestCase):
    def test_good_answer_passes_every_check(self):
        (answer, err), _ = run(GOOD)
        self.assertIsNone(err)
        self.assertTrue(answer["checks"]["passed"])
        self.assertEqual(answer["about_listed"][0]["name"], "Malaria")
        self.assertIn("not a diagnosis", answer["disclaimer"])
        self.assertEqual(answer["prompt_version"], assistant.PROMPT_VERSION)

    def test_plain_text_version_keeps_the_disclaimer(self):
        (answer, _), _ = run(GOOD)
        self.assertIn("not a diagnosis", assistant.answer_as_text(answer))


class ChecksRemoveBadLines(unittest.TestCase):
    def check(self, **changes):
        (answer, err), _ = run({**GOOD, **changes})
        self.assertIsNone(err)
        return answer

    def test_illness_not_in_the_list_removed(self):
        a = self.check(about_listed=[{"id": "dengue", "comment": "Could be."}])
        self.assertEqual(a["about_listed"], [])
        self.assertIn("not in the software's list", a["checks"]["removed"][0])

    def test_lowering_urgency_removed(self):
        a = self.check(summary="This is not urgent and the patient can go home.")
        self.assertEqual(a["summary"], "")
        self.assertIn("lowers the urgency", a["checks"]["removed"][0])

    def test_diagnosis_claim_removed(self):
        a = self.check(about_listed=[{"id": "malaria", "comment": "The patient has malaria."}])
        self.assertEqual(a["about_listed"], [])
        self.assertFalse(a["checks"]["passed"])

    def test_medicine_dose_removed(self):
        a = self.check(questions_to_ask=["Give paracetamol 500 mg now?", "Any travel?"])
        self.assertEqual(a["questions_to_ask"], ["Any travel?"])

    def test_stopping_medicine_removed(self):
        self.assertTrue(problem_with("Tell her to stop taking the tablets."))

    def test_too_many_questions_cut(self):
        a = self.check(questions_to_ask=[f"Question {i}?" for i in range(9)])
        self.assertEqual(len(a["questions_to_ask"]), MAX_QUESTIONS)

    def test_other_possibility_repeating_the_list_dropped(self):
        a = self.check(other_possibilities=[{"name": "Malaria", "reason": "x"}])
        self.assertEqual(a["other_possibilities"], [])

    def test_normal_clinical_wording_is_kept(self):
        for ok in ("Blood sugar 2.5 mmol/L is low.", "Hb below 7 g/dL is a sign of severe malaria.",
                   "Ask about travel to a malaria area.", "Oxygen 91% needs rechecking.",
                   "Blood sugar 250 mg/dL may be in the wrong unit."):
            self.assertIsNone(problem_with(ok), ok)


class UnusableAnswers(unittest.TestCase):
    def test_refusal(self):
        (answer, err), _ = run(GOOD, stop_reason="refusal")
        self.assertIsNone(answer)
        self.assertIn("could not answer", err)

    def test_cut_off(self):
        (_a, err), _ = run(GOOD, stop_reason="max_tokens")
        self.assertIn("cut off", err)

    def test_unreadable(self):
        (_a, err), _ = run(text="not json")
        self.assertIn("could not be read", err)

    def test_check_answer_survives_missing_boxes(self):
        out = check_answer({}, {"malaria": "Malaria"})
        self.assertTrue(out.passed)
        self.assertEqual(out.summary, "")


class AuditRecord(unittest.TestCase):
    """Stage 5b: the record of each AI request (audit/ai_log.py)."""

    def record(self, answer=None, **fake):
        p = prepare_patient({**PATIENT, "symptoms": "SECRET-SYMPTOM-WORDS"})
        a, d = assess(p), find_possibilities(p)
        run = assistant.run_ai(p, a, d, client=FakeClient(answer, **fake))
        return run, ai_log.build_record(run, a, d), assistant.build_user_message(p, a, d)

    def test_record_holds_versions_and_ids_but_no_patient_text(self):
        run, rec, message = self.record(GOOD)
        self.assertEqual(rec["outcome"], "answered")
        self.assertEqual(rec["prompt_version"], assistant.PROMPT_VERSION)
        self.assertTrue(rec["rules_version"] and rec["kb_version"])
        self.assertIn("malaria", rec["possibility_ids"])
        self.assertEqual(rec["input_sha256"], assistant.fingerprint(message))
        text = json.dumps(rec)
        self.assertNotIn("SECRET-SYMPTOM-WORDS", text)
        self.assertNotIn("TEST-55", text)

    def test_removed_lines_are_recorded_with_the_raw_answer(self):
        bad = {**GOOD, "summary": "This is not urgent."}
        _run, rec, _ = self.record(bad)
        self.assertEqual(rec["outcome"], "answered_with_removals")
        self.assertEqual(rec["raw_answer"]["summary"], "This is not urgent.")  # what the AI wrote
        self.assertEqual(rec["checked_answer"]["summary"], "")                # what was shown
        self.assertEqual(len(rec["removed"]), 1)

    def test_errors_are_recorded(self):
        _run, rec, _ = self.record(GOOD, stop_reason="refusal")
        self.assertEqual(rec["outcome"], "error")
        self.assertIn("could not answer", rec["error"])
        self.assertIsNone(rec["checked_answer"])

    def test_record_matches_the_database_rules(self):
        _run, rec, _ = self.record(GOOD)
        self.assertRegex(rec["input_sha256"], r"^[0-9a-f]{64}$")
        self.assertIn(rec["safety_level"], {"URGENT", "PRIORITY", "NONE"})
        self.assertGreaterEqual(rec["duration_ms"], 0)
        for key in ("user_id", "clinic_id", "created_at"):   # filled in by the database
            self.assertNotIn(key, rec)


if __name__ == "__main__":
    unittest.main()
