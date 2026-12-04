"""Tests for the web server. The AI is never really called here."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from ironclad_engine.api.server import app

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

    def test_with_ai(self):
        with patch("ironclad_engine.ai.assistant.try_get_answer",
                   return_value=({"summary": "Could be ..."}, None)) as fake:
            data = client.post("/api/check", json={**URGENT_PATIENT, "use_ai": True}).json()
        fake.assert_called_once()
        self.assertEqual(data["ai"]["answer"]["summary"], "Could be ...")
        self.assertIsNone(data["ai"]["error"])

    def test_ai_error_still_returns_safety(self):
        with patch("ironclad_engine.ai.assistant.try_get_answer",
                   return_value=(None, "AI not available: no API key is set on the server.")):
            data = client.post("/api/check", json=URGENT_PATIENT).json()
        self.assertEqual(data["safety"]["level"], "URGENT")
        self.assertIn("no API key", data["ai"]["error"])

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
