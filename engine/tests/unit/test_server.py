"""Tests for the web server. The AI is never really called here."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from ironclad_engine.ai.assistant import AiRun
from ironclad_engine.api.server import app
from ironclad_engine.api.supabase_rest import SupabaseError

from .helpers import as_health_worker

client = TestClient(app)

URGENT_PATIENT = {
    "file_number": "TEST-9",
    "age": "62",
    "sex": "M",
    "readings": {"bp_systolic": "186", "bp_diastolic": "118"},
    "symptoms": "chest pain",
}


class TestPages(unittest.TestCase):
    def test_front_door(self):
        res = client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn('data-type="health_worker"', res.text)  # patient / health worker choice first
        self.assertIn("Content-Security-Policy", res.headers)

    def test_clinic_page(self):
        res = client.get("/clinic")
        self.assertEqual(res.status_code, 200)
        self.assertIn("IRONCLAD AI HEALTH", res.text)
        self.assertIn('id="clinic-main" hidden', res.text)  # hidden until login checked

    def test_static_and_pwa_files(self):
        for path in ["/static/app.js", "/static/styles.css", "/static/icon.svg",
                     "/sw.js", "/manifest.webmanifest"]:
            with self.subTest(path=path):
                self.assertEqual(client.get(path).status_code, 200)

    def test_health(self):
        data = client.get("/api/health").json()
        self.assertTrue(data["ok"])
        self.assertIn("ai_configured", data)


class TestCheck(unittest.TestCase):
    def setUp(self):
        as_health_worker(self)

    def test_safety_only(self):
        res = client.post("/api/check", json={**URGENT_PATIENT, "use_ai": False})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["safety"]["level"], "URGENT")
        self.assertTrue(data["safety"]["banner"].startswith("URGENT"))
        self.assertFalse(data["ai"]["requested"])
        self.assertIsNone(data["ai"]["answer"])
        self.assertEqual(res.headers["Cache-Control"], "no-store")

    def ai_run(self, answer=None, error=None):
        return AiRun(input_sha256="0" * 64, answer=answer, error=error)

    def test_with_ai(self):
        saved = []
        with (patch("ironclad_engine.ai.assistant.run_ai",
                    return_value=self.ai_run({"summary": "Could be ..."})) as fake,
              patch("ironclad_engine.audit.ai_log.sb.request",
                    side_effect=lambda *a, **kw: saved.append(kw))):
            data = client.post("/api/check", json={**URGENT_PATIENT, "use_ai": True}).json()
        fake.assert_called_once()
        self.assertEqual(data["ai"]["answer"]["summary"], "Could be ...")
        self.assertIsNone(data["ai"]["error"])
        self.assertTrue(data["ai"]["audit"]["saved"])
        self.assertEqual(saved[0]["token"], "token")          # saved with the nurse's own login
        self.assertEqual(saved[0]["json_body"]["safety_level"], "URGENT")

    def test_ai_error_still_returns_safety_and_is_recorded(self):
        saved = []
        with (patch("ironclad_engine.ai.assistant.run_ai",
                    return_value=self.ai_run(error="AI not available: no API key is set on the server.")),
              patch("ironclad_engine.audit.ai_log.sb.request",
                    side_effect=lambda *a, **kw: saved.append(kw))):
            data = client.post("/api/check", json=URGENT_PATIENT).json()
        self.assertEqual(data["safety"]["level"], "URGENT")
        self.assertIn("no API key", data["ai"]["error"])
        self.assertEqual(saved[0]["json_body"]["outcome"], "error")

    def test_record_failure_never_stops_the_check(self):
        with (patch("ironclad_engine.ai.assistant.run_ai",
                    return_value=self.ai_run({"summary": "x"})),
              patch("ironclad_engine.audit.ai_log.sb.request",
                    side_effect=SupabaseError(503, "Cannot reach Supabase."))):
            res = client.post("/api/check", json=URGENT_PATIENT)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["ai"]["audit"]["saved"])
        self.assertIn("still valid", res.json()["ai"]["audit"]["note"])

    def test_safety_only_check_makes_no_ai_record(self):
        with patch("ironclad_engine.audit.ai_log.sb.request") as fake:
            data = client.post("/api/check", json={**URGENT_PATIENT, "use_ai": False}).json()
        fake.assert_not_called()
        self.assertIsNone(data["ai"]["audit"])

    def test_blank_form_fields(self):
        body = {"use_ai": False, "age": "", "sex": "", "pregnant": "",
                "readings": {"pulse": "", "blood_sugar_mmol": "HI"}, "symptoms": "vomiting"}
        data = client.post("/api/check", json=body).json()
        self.assertEqual(data["safety"]["level"], "URGENT")

    def test_bad_number_is_422(self):
        res = client.post("/api/check", json={"use_ai": False, "age": "forty",
                                              "readings": {}})
        self.assertEqual(res.status_code, 422)


if __name__ == "__main__":
    unittest.main()
