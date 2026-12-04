"""Everyone logs in; each account is a patient or a health worker, and
people choose which one every time before logging in.

The health worker page's check (/api/check) is refused to anyone who is
not a logged-in health worker. Choosing "health worker" only changes the
screens: database access to patients still needs a role set by the
founder or a clinic admin (tested in supabase/tests).
"""
from unittest.mock import patch

from .test_v1 import H, V1Base

CHECK = {"age": 40, "readings": {"pulse": 80}, "use_ai": False}


class AccountFake:
    """Adds Supabase's /auth/v1/user (who am I?) to the fake Supabase."""

    def __init__(self, fake, account_type="patient"):
        self.fake, self.account_type, self.saved_types = fake, account_type, []

    def __call__(self, method, path, **kw):
        if path == "/auth/v1/user":
            if method == "PUT":
                self.account_type = kw["json_body"]["data"]["account_type"]
                self.saved_types.append(self.account_type)
                return {}
            meta = {"account_type": self.account_type} if self.account_type else {}
            return {"id": "user-1", "email": "pat@example.com", "user_metadata": meta}
        return self.fake(method, path, **kw)


class AccountBase(V1Base):
    account_type = "patient"

    def setUp(self):
        super().setUp()
        self.accounts = AccountFake(self.fake, self.account_type)
        p = patch("ironclad_engine.api.supabase_rest.request", self.accounts)
        p.start()
        self.addCleanup(p.stop)

    def login(self, account_type=None):
        return super().login(account_type or self.account_type or "patient")

    def try_login(self, account_type):
        return self.client.post("/api/v1/auth/login", headers=H, json={
            "email": "pat@example.com", "password": "secret1", "account_type": account_type})


class TestSignup(AccountBase):
    def signup(self, **extra):
        return self.client.post("/api/v1/auth/signup", headers=H,
                                json={"email": "new@example.com", "password": "secret1", **extra})

    def test_must_choose_patient_or_health_worker(self):
        self.assertEqual(self.signup().status_code, 422)
        self.assertEqual(self.signup(account_type="doctor-in-charge").status_code, 422)

    def test_choice_is_stored_as_account_type(self):
        sent = {}

        def spy(method, path, **kw):
            if path == "/auth/v1/signup":
                sent.update(kw["json_body"])
            return self.accounts(method, path, **kw)

        with patch("ironclad_engine.api.supabase_rest.request", spy):
            self.signup(account_type="health_worker")
        self.assertEqual(sent["data"], {"account_type": "health_worker"})


class TestPatientAccount(AccountBase):
    def test_me_says_patient(self):
        self.login()
        me = self.client.get("/api/v1/me").json()
        self.assertEqual(me["account_type"], "patient")
        self.assertEqual(me["email"], "pat@example.com")

    def test_patient_cannot_use_health_worker_check(self):
        self.login()
        res = self.client.post("/api/check", headers=H, json=CHECK)
        self.assertEqual(res.status_code, 403)

    def test_login_must_say_which_type_was_chosen(self):
        res = self.client.post("/api/v1/auth/login", headers=H,
                               json={"email": "pat@example.com", "password": "secret1"})
        self.assertEqual(res.status_code, 422)

    def test_choosing_health_worker_with_a_patient_account_is_refused(self):
        res = self.try_login("health_worker")
        self.assertEqual(res.status_code, 403)
        self.assertIn("registered as a patient account", res.json()["detail"])
        self.assertNotIn("ic_access=", res.headers.get("set-cookie", ""))  # not logged in
        self.assertIn(("POST", "/auth/v1/logout", None), self.fake.calls)  # session ended
        self.assertEqual(self.accounts.saved_types, [])  # type not changed
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)


class TestHealthWorkerAccount(AccountBase):
    account_type = "health_worker"

    def test_health_worker_can_use_check(self):
        self.login()
        res = self.client.post("/api/check", headers=H, json=CHECK)
        self.assertEqual(res.status_code, 200)
        self.assertIn("safety", res.json())

    def test_check_needs_the_safety_header(self):
        self.login()
        self.assertEqual(self.client.post("/api/check", json=CHECK).status_code, 403)

    def test_me_has_no_patient_profile(self):
        self.login()
        me = self.client.get("/api/v1/me").json()
        self.assertEqual(me["account_type"], "health_worker")
        self.assertIsNone(me["profile"])


class TestNotLoggedIn(AccountBase):
    def test_check_refused(self):
        res = self.client.post("/api/check", headers=H, json=CHECK)
        self.assertEqual(res.status_code, 401)

    def test_fake_login_token_refused(self):
        # A made-up token is checked with Supabase, not just read.
        def reject(method, path, **kw):
            if path == "/auth/v1/user":
                from ironclad_engine.api import supabase_rest as sb
                raise sb.SupabaseError(401, "invalid JWT")
            return self.accounts(method, path, **kw)

        with patch("ironclad_engine.api.supabase_rest.request", reject):
            res = self.client.post("/api/check", json=CHECK,
                                   headers={**H, "Authorization": "Bearer made.up.token"})
        self.assertEqual(res.status_code, 401)


class TestOlderAccounts(AccountBase):
    account_type = None  # made before account types existed

    def test_first_choice_at_login_is_kept(self):
        self.assertEqual(self.try_login("health_worker").status_code, 200)
        self.assertEqual(self.accounts.saved_types, ["health_worker"])
        self.assertEqual(self.client.get("/api/v1/me").json()["account_type"], "health_worker")
        self.assertEqual(self.try_login("patient").status_code, 403)  # cannot switch later


class TestSignoffPage(AccountBase):
    account_type = "health_worker"

    def test_health_worker_gets_the_list(self):
        self.login()
        res = self.client.get("/api/signoff", headers=H)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["sections"])
        self.assertEqual(self.client.get("/clinic/signoff").status_code, 200)

    def test_not_logged_in_refused(self):
        self.assertEqual(self.client.get("/api/signoff", headers=H).status_code, 401)


class TestSignoffPatientRefused(AccountBase):
    def test_patient_refused(self):
        self.login()
        self.assertEqual(self.client.get("/api/signoff", headers=H).status_code, 403)


class TestKnowledgePage(AccountBase):
    account_type = "health_worker"

    def test_health_worker_sees_the_knowledge_base(self):
        self.login()
        data = self.client.get("/api/knowledge", headers=H).json()
        self.assertTrue(data["ok"])
        self.assertGreaterEqual(data["counts"]["sources"], 2)
        self.assertEqual(self.client.get("/clinic/knowledge").status_code, 200)

    def test_review_pack_has_what_it_needs(self):
        # Stage 3d: the printable pack needs plain names and the number rules.
        self.login()
        data = self.client.get("/api/knowledge", headers=H).json()
        self.assertEqual(data["finding_names"]["painful-urination"], "Pain or burning when passing urine")
        self.assertEqual(len(data["readings"]), data["counts"]["reading_findings"])
        for c in data["conditions"]:
            for f in c["findings"]:
                self.assertIn(f["finding"], data["finding_names"])
        page = self.client.get("/clinic/knowledge/review")
        self.assertEqual(page.status_code, 200)
        self.assertIn("review.js", page.text)

    def test_not_logged_in_refused(self):
        self.assertEqual(self.client.get("/api/knowledge", headers=H).status_code, 401)
