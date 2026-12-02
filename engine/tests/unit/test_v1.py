"""Tests for the V1 patient app API. Supabase is faked; nothing leaves this computer."""
import base64
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from ironclad_engine.api import supabase_rest as sb
from ironclad_engine.api.server import app

H = {"X-Ironclad": "1"}


def fake_token(sub="user-1", email="pat@example.com"):
    def b64(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'none'})}.{b64({'sub': sub, 'email': email})}.sig"


class FakeSupabase:
    """Just enough of Supabase Auth + REST for the V1 endpoints."""

    def __init__(self):
        self.patient = None
        self.visits = []
        self.assessments = []
        self.fail_visits = False
        self.calls = []

    def session(self):
        return {"access_token": fake_token(), "refresh_token": "r1", "expires_in": 3600}

    def __call__(self, method, path, *, token=None, json_body=None, params=None, prefer=None):
        self.calls.append((method, path, params))
        if path == "/auth/v1/token":
            if params["grant_type"] == "password" and json_body["password"] != "secret1":
                raise sb.SupabaseError(400, "Invalid login credentials")
            if params["grant_type"] == "refresh_token" and json_body["refresh_token"] != "r1":
                raise sb.SupabaseError(400, "Invalid Refresh Token")
            return self.session()
        if path == "/auth/v1/signup":
            return {"id": "user-1"}  # email confirmation on: no session
        if path == "/auth/v1/logout":
            return None
        assert token, "database calls must use the user's token"
        if path == "/rest/v1/patients":
            if method == "GET":
                return [self.patient] if self.patient else []
            row = dict(self.patient or {"id": "pat-1"}, **json_body)
            self.patient = row
            return [row]
        if path == "/rest/v1/visits":
            if method == "GET":
                return [dict(v, assessments=[a for a in self.assessments
                                             if a["visit_id"] == v["id"]]) for v in self.visits]
            if self.fail_visits:
                raise sb.SupabaseError(400, "new row violates row-level security policy")
            v = dict(json_body, id=f"v{len(self.visits) + 1}", recorded_at="2026-12-02T10:00:00Z")
            self.visits.append(v)
            return [v]
        if path == "/rest/v1/assessments":
            self.assessments.append(json_body)
            return None
        raise AssertionError(f"unexpected call {method} {path}")


class V1Base(unittest.TestCase):
    def setUp(self):
        self.fake = FakeSupabase()
        p = patch("ironclad_engine.api.supabase_rest.request", self.fake)
        p.start()
        self.addCleanup(p.stop)
        self.client = TestClient(app)

    def login(self):
        res = self.client.post("/api/v1/auth/login", headers=H,
                               json={"email": "pat@example.com", "password": "secret1"})
        self.assertEqual(res.status_code, 200)
        return res

    def make_profile(self, **kw):
        body = {"full_name": "Test Patient", "date_of_birth": "1964-05-01", "sex": "M",
                "conditions": ["hypertension"], "medicines": []}
        body.update(kw)
        return self.client.put("/api/v1/me/profile", headers=H, json=body)


class TestPagesAndAuth(V1Base):
    def test_app_page(self):
        res = self.client.get("/app")
        self.assertEqual(res.status_code, 200)
        self.assertIn("/static/v1.js", res.text)
        self.assertIn("Content-Security-Policy", res.headers)
        self.assertEqual(self.client.get("/static/v1.js").status_code, 200)

    def test_status(self):
        data = self.client.get("/api/v1/status").json()
        self.assertIn("supabase_configured", data)
        self.assertTrue(data["rules_version"])

    def test_post_without_header_blocked(self):
        res = self.client.post("/api/v1/auth/login",
                               json={"email": "pat@example.com", "password": "secret1"})
        self.assertEqual(res.status_code, 403)

    def test_me_requires_login(self):
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)

    def test_login_sets_httponly_cookies(self):
        res = self.login()
        cookies = res.headers.get_list("set-cookie")
        self.assertTrue(any(c.startswith("ic_access=") for c in cookies))
        for c in cookies:
            self.assertIn("HttpOnly", c)
            self.assertIn("SameSite=strict", c)
        self.assertNotIn("access_token", res.text)  # token never in the page

    def test_wrong_password(self):
        res = self.client.post("/api/v1/auth/login", headers=H,
                               json={"email": "pat@example.com", "password": "wrong-1"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("Invalid login", res.json()["detail"])

    def test_signup_needing_email_confirmation(self):
        data = self.client.post("/api/v1/auth/signup", headers=H,
                                json={"email": "new@example.com", "password": "secret1"}).json()
        self.assertFalse(data["logged_in"])
        self.assertIn("email", data["message"])

    def test_refresh_when_access_cookie_expired(self):
        self.login()
        self.client.cookies.delete("ic_access", path="/api/v1")
        res = self.client.get("/api/v1/me")
        self.assertEqual(res.status_code, 200)
        self.assertIn(("POST", "/auth/v1/token", {"grant_type": "refresh_token"}), self.fake.calls)

    def test_logout_clears_cookies(self):
        self.login()
        self.client.post("/api/v1/auth/logout", headers=H)
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)


class TestJourney(V1Base):
    def test_full_journey(self):
        self.login()
        self.assertIsNone(self.client.get("/api/v1/me").json()["profile"])

        res = self.make_profile()
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["profile"]["full_name"], "Test Patient")

        res = self.client.post("/api/v1/me/checks", headers=H, json={
            "readings": {"bp_systolic": "186", "bp_diastolic": "118", "pulse": "96"},
            "symptoms": "chest pain, no vomiting", "duration": "1 hour"})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["safety"]["level"], "URGENT")
        self.assertIn("10177", data["safety"]["banner"])  # SAFETY.md rule 5
        self.assertTrue(data["saved"])

        visit = self.fake.visits[0]
        self.assertEqual(visit["patient_id"], "pat-1")
        self.assertEqual(visit["bp_systolic"], 186.0)
        self.assertEqual(visit["conditions"], ["hypertension"])
        saved = self.fake.assessments[0]
        self.assertEqual(saved["audience"], "patient")
        self.assertEqual(saved["level"], "URGENT")
        self.assertTrue(saved["rules_version"])
        self.assertFalse(saved["ai_requested"])

        visits = self.client.get("/api/v1/me/history").json()["visits"]
        self.assertEqual(len(visits), 1)
        self.assertEqual(visits[0]["assessments"][0]["level"], "URGENT")

    def test_no_danger_wording(self):
        self.login()
        self.make_profile()
        data = self.client.post("/api/v1/me/checks", headers=H, json={
            "readings": {"bp_systolic": "120", "bp_diastolic": "80"}}).json()
        self.assertEqual(data["safety"]["level"], "NONE")
        self.assertIn("No danger signs", data["safety"]["banner"])

    def test_check_needs_profile(self):
        self.login()
        res = self.client.post("/api/v1/me/checks", headers=H, json={"readings": {}})
        self.assertEqual(res.status_code, 409)

    def test_result_shown_even_if_save_fails(self):
        self.login()
        self.make_profile()
        self.fake.fail_visits = True
        data = self.client.post("/api/v1/me/checks", headers=H, json={
            "readings": {"oxygen_pct": "85"}}).json()
        self.assertEqual(data["safety"]["level"], "URGENT")
        self.assertFalse(data["saved"])
        self.assertIn("Not saved", data["save_error"])

    def test_child_rules_from_date_of_birth(self):
        self.login()
        dob = date(date.today().year - 10, 1, 1).isoformat()
        self.make_profile(date_of_birth=dob)
        data = self.client.post("/api/v1/me/checks", headers=H, json={
            "readings": {}, "symptoms": "vomits everything"}).json()
        self.assertEqual(data["safety"]["level"], "URGENT")
        self.assertTrue(any("child" in n for n in data["safety"]["notes"]))

    def test_pregnancy_ignored_for_male_profile(self):
        self.login()
        self.make_profile(sex="M")
        self.client.post("/api/v1/me/checks", headers=H, json={
            "pregnant": "yes", "pregnancy_weeks": "30", "readings": {}})
        self.assertIsNone(self.fake.visits[0]["pregnant"])

    def test_bad_number_is_422(self):
        self.login()
        self.make_profile()
        res = self.client.post("/api/v1/me/checks", headers=H, json={"readings": {"pulse": "fast"}})
        self.assertEqual(res.status_code, 422)

    def test_sa_id_in_name_refused(self):
        self.login()
        res = self.make_profile(full_name="Thabo 800101 5009 087")
        self.assertEqual(res.status_code, 422)

    def test_future_birth_date_refused(self):
        self.login()
        res = self.make_profile(date_of_birth=f"{date.today().year + 1}-01-01")
        self.assertEqual(res.status_code, 422)


class TestHelpers(unittest.TestCase):
    def test_token_claims(self):
        self.assertEqual(sb.token_claims(fake_token(sub="abc"))["sub"], "abc")
        with self.assertRaises(sb.SupabaseError):
            sb.token_claims("not-a-token")

    def test_env_file_does_not_override(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ".env"
            path.write_text("# comment\nIC_TEST_A=from_file\nIC_TEST_B=from_file\nIC_TEST_C=\n",
                            encoding="utf-8")
            with patch.dict(os.environ, {"IC_TEST_B": "real"}, clear=False):
                sb.load_env_file(path)
                self.assertEqual(os.environ["IC_TEST_A"], "from_file")
                self.assertEqual(os.environ["IC_TEST_B"], "real")
                self.assertNotIn("IC_TEST_C", os.environ)
            os.environ.pop("IC_TEST_A", None)


if __name__ == "__main__":
    unittest.main()
