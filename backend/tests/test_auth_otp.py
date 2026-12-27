"""No live mail or OAuth calls: test production-mode auth with controlled fixtures."""
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from fastapi.testclient import TestClient

from shruti_backend.config import Settings
from shruti_backend.main import create_app


class OTPTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.settings = replace(Settings.load(), database=Path(tmp.name) / "db.sqlite3",
                                origin="https://shruti.example.invalid", local_auth=False,
                                email_auth=True, smtp_host="smtp.example.invalid", smtp_user="test",
                                smtp_password="fixture", smtp_from="auth@example.invalid",
                                github_id="gh", github_secret="fixture", google_id="google",
                                google_secret="fixture")
        self.app = create_app(self.settings)
        self.client = TestClient(self.app, base_url=self.settings.origin)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.mail = patch("shruti_backend.auth.send_otp").start()
        self.addCleanup(patch.stopall)

    def post(self, path, **data):
        return self.client.post("/api/v1/auth/" + path, headers=self.headers, json=data)

    def register(self, password="abcdef"):
        return self.post("register", email="dev@example.invalid", password=password,
                         name="Dev User", accepted=True)

    def code(self):
        return self.mail.call_args.args[2]

    def assert_locked(self):
        self.assertIsNone(self.client.get("/api/v1/auth/session").json()["user"])
        self.assertEqual(self.client.get("/api/v1/workspace").status_code, 401)

    def test_signup_login_and_replay(self):
        self.assertEqual(self.register("short").status_code, 400)
        password = "six-or-more-" * 100
        r = self.register(password)
        self.assertEqual(r.status_code, 202, r.text)
        self.assertTrue(r.json()["otpRequired"])
        self.assertNotIn(self.code(), r.text)
        self.assertIn("HttpOnly", r.headers["set-cookie"])
        self.assertIn("Secure", r.headers["set-cookie"])
        self.assert_locked()
        code = self.code()
        # A different browser cannot use the code.
        other = TestClient(self.app, base_url=self.settings.origin)
        self.assertEqual(other.post("/api/v1/auth/otp/verify", headers=self.headers,
                                   json={"code": code}).status_code, 400)
        other.close()
        self.assertEqual(self.post("otp/verify", code=code).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/workspace").status_code, 200)
        self.assertEqual(self.post("otp/verify", code=code).status_code, 400)
        self.assertEqual(self.post("logout").status_code, 200)
        self.assert_locked()
        self.assertEqual(self.post("login", email="dev@example.invalid", password="bad").status_code, 401)
        self.assertEqual(self.post("login", email="dev@example.invalid", password=password).status_code, 202)
        self.assert_locked()
        self.assertEqual(self.post("otp/verify", code=self.code()).status_code, 200)

    def test_expiry_and_attempt_limit(self):
        self.assertEqual(self.register().status_code, 202)
        code = self.code()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.assertEqual(self.post("otp/verify", code=wrong).status_code, 400)
        self.assertEqual(self.post("otp/verify", code=code).status_code, 400)
        self.assertEqual(self.register().status_code, 202)
        with self.app.state.db.connect(write=True) as c:
            c.execute("UPDATE auth_otp_challenges SET expires=?", (int(time.time())-1,))
        self.assertEqual(self.post("otp/verify", code=self.code()).status_code, 400)
        self.assert_locked()

    def test_delivery_failure(self):
        self.mail.side_effect = OSError("fixture")
        self.assertEqual(self.register().status_code, 503)
        self.assert_locked()
        with self.app.state.db.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM auth_otp_challenges").fetchone()[0], 0)

    def test_provider_flows(self):
        import httpx
        for provider in ("google", "github"):
            start = self.client.get("/api/v1/auth/" + provider, follow_redirects=False)
            self.assertEqual(start.status_code, 303)
            params = parse_qs(urlsplit(start.headers["location"]).query)
            state = params["state"][0]
            self.assertEqual(params["code_challenge_method"], ["S256"])
            responses = ([{"access_token": "fixture"}, {"sub": "123", "email": "dev@example.invalid",
                           "email_verified": True, "name": "Google Dev"}] if provider == "google" else
                         [{"access_token": "fixture"}, {"id": 42, "login": "githubdev"},
                          [{"primary": True, "verified": True, "email": "dev@example.invalid"}]])
            request = httpx.Request("GET", "https://example.invalid")
            with patch("shruti_backend.auth.httpx.Client") as cls:
                client = cls.return_value.__enter__.return_value
                client.post.return_value = httpx.Response(200, json=responses[0], request=request)
                client.get.side_effect = [httpx.Response(200, json=x, request=request) for x in responses[1:]]
                r = self.client.get("/api/v1/auth/" + provider + "/callback",
                                    params={"code": "fixture", "state": state}, follow_redirects=False)
            self.assertEqual(r.status_code, 303, r.text)
            self.assertTrue(r.headers["location"].endswith("/signin?auth=otp"), r.headers["location"])
            self.assert_locked()
            self.assertEqual(self.post("otp/verify", code=self.code()).status_code, 200)
            self.assertEqual(self.post("logout").status_code, 200)
        with self.app.state.db.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM users").fetchone()[0], 2)

    def test_password_reset_requires_bound_otp_and_revokes_sessions(self):
        email = "dev@example.invalid"
        old_password = "original-password"
        new_password = "replacement-password"
        self.assertEqual(self.register(old_password).status_code, 202)
        self.assertEqual(self.post("otp/verify", code=self.code()).status_code, 200)
        original_session = self.client.cookies.get("shruti_session")

        # Capture another browser's outstanding login challenge and an old
        # authenticated cookie. Both must stop working after successful reset.
        other = TestClient(self.app, base_url=self.settings.origin)
        self.addCleanup(other.close)
        other.cookies.set("shruti_session", original_session)
        self.assertEqual(other.get("/api/v1/workspace").status_code, 200)
        self.assertEqual(other.post("/api/v1/auth/login", headers=self.headers,
                                   json={"email": email, "password": old_password}).status_code, 202)
        old_otp = self.code()

        r = self.post("password-reset/start", email=email)
        self.assertEqual(r.status_code, 202, r.text)
        reset_otp = self.code()
        self.assertEqual(self.mail.call_args.kwargs["purpose"], "password_reset")
        self.assertNotIn(reset_otp, r.text)
        self.assertIn("HttpOnly", r.headers["set-cookie"])
        self.assertIn("Secure", r.headers["set-cookie"])
        self.assertEqual(self.client.get("/api/v1/auth/session").json()["otpPending"], "password_reset")
        self.assertEqual(self.post("otp/verify", code=reset_otp).status_code, 400)
        self.assertEqual(other.post("/api/v1/auth/password-reset/complete", headers=self.headers,
                                   json={"code": reset_otp, "password": new_password}).status_code, 400)
        self.assertEqual(self.post("password-reset/complete", code=reset_otp, password="short").status_code, 422)
        r = self.post("password-reset/complete", code=reset_otp, password=new_password)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["signInRequired"])
        self.assert_locked()
        self.assertEqual(other.get("/api/v1/workspace").status_code, 401)
        self.assertEqual(other.post("/api/v1/auth/otp/verify", headers=self.headers,
                                   json={"code": old_otp}).status_code, 400)
        self.assertEqual(self.post("password-reset/complete", code=reset_otp,
                                   password=new_password).status_code, 400)
        self.assertEqual(self.post("login", email=email, password=old_password).status_code, 401)
        self.assertEqual(self.post("login", email=email, password=new_password).status_code, 202)
        self.assert_locked()
        self.assertEqual(self.post("otp/verify", code=self.code()).status_code, 200)

    def test_password_reset_unknown_and_expired_or_exhausted_challenges(self):
        self.assertEqual(self.register().status_code, 202)
        self.assertEqual(self.post("otp/verify", code=self.code()).status_code, 200)
        self.assertEqual(self.post("logout").status_code, 200)
        known = self.post("password-reset/start", email="dev@example.invalid")
        self.assertEqual(known.status_code, 202)
        actual_code = self.code()
        count = self.mail.call_count
        unknown = self.post("password-reset/start", email="unknown@example.invalid")
        self.assertEqual(unknown.status_code, known.status_code)
        self.assertEqual(unknown.json(), known.json())
        self.assertEqual(self.mail.call_count, count)
        self.assertIn("shruti_otp=", unknown.headers["set-cookie"])
        self.assertEqual(self.post("password-reset/complete", code=actual_code,
                                   password="another-password").status_code, 400)
        self.assert_locked()
        self.assertEqual(self.post("password-reset/start", email="dev@example.invalid").status_code, 202)
        code = self.code()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.assertEqual(self.post("password-reset/complete", code=wrong,
                                       password="another-password").status_code, 400)
        self.assertEqual(self.post("password-reset/complete", code=code,
                                   password="another-password").status_code, 400)
        self.assertEqual(self.post("password-reset/start", email="dev@example.invalid").status_code, 202)
        with self.app.state.db.connect(write=True) as c:
            c.execute("UPDATE auth_otp_challenges SET expires=? WHERE kind='password_reset'",
                      (int(time.time()) - 1,))
        self.assertEqual(self.post("password-reset/complete", code=self.code(),
                                   password="another-password").status_code, 400)
        self.assert_locked()

    def test_password_reset_disabled_in_development_and_delivery_failure_is_conditional(self):
        self.assertEqual(self.register().status_code, 202)
        self.assertEqual(self.post("otp/verify", code=self.code()).status_code, 200)
        self.assertEqual(self.post("logout").status_code, 200)
        self.mail.side_effect = OSError("fixture failure")
        r = self.post("password-reset/start", email="dev@example.invalid")
        self.assertEqual(r.status_code, 202, r.text)
        self.assertEqual(self.post("password-reset/complete", code=self.code(),
                                   password="another-password").status_code, 400)
        self.assert_locked()
        self.app.state.settings = replace(self.settings, origin="http://localhost:3000", local_auth=True,
                                          email_auth=False, smtp_host="", smtp_user="",
                                          smtp_password="", smtp_from="")
        self.assertEqual(self.post("password-reset/start", email="dev@example.invalid").status_code, 403)
        self.assertEqual(self.post("password-reset/complete", code="000000",
                                   password="another-password").status_code, 403)

    def test_cancel_pending_reset_is_origin_bound_and_does_not_sign_out(self):
        self.assertEqual(self.register().status_code, 202)
        self.assertEqual(self.post("otp/verify", code=self.code()).status_code, 200)
        self.assertEqual(self.post("password-reset/start", email="dev@example.invalid").status_code, 202)
        code = self.code()
        self.assertEqual(self.client.post("/api/v1/auth/otp/cancel", json={}).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/auth/session").json()["otpPending"], "password_reset")
        self.assertEqual(self.post("otp/cancel").status_code, 200)
        self.assertIsNone(self.client.get("/api/v1/auth/session").json()["otpPending"])
        self.assertEqual(self.client.get("/api/v1/workspace").status_code, 200)
        self.assertEqual(self.post("password-reset/complete", code=code,
                                   password="replacement-password").status_code, 400)

    def test_password_reset_resend_is_rate_limited(self):
        for _ in range(8):
            self.assertEqual(self.post("password-reset/start", email="unknown@example.invalid").status_code, 202)
        self.assertEqual(self.post("password-reset/start", email="unknown@example.invalid").status_code, 429)
        self.assertEqual(self.mail.call_count, 0)

    def test_logout_invalidates_pending_oauth_browser_state(self):
        for provider in ("google", "github"):
            started = self.client.get("/api/v1/auth/" + provider, follow_redirects=False)
            state = parse_qs(urlsplit(started.headers["location"]).query)["state"][0]
            self.assertEqual(self.post("logout").status_code, 200)
            with patch("shruti_backend.auth.httpx.Client") as network:
                callback = self.client.get("/api/v1/auth/" + provider + "/callback",
                                           params={"code": "fixture", "state": state},
                                           follow_redirects=False)
                self.assertEqual(callback.status_code, 303)
                self.assertIn("failed", callback.headers["location"])
                network.assert_not_called()
            self.assert_locked()

    def test_old_session_rejected(self):
        from shruti_backend.db import digest
        with self.app.state.db.connect(write=True) as c:
            c.execute("INSERT INTO users VALUES('old',NULL,'Old',NULL,NULL)")
            c.execute("INSERT INTO sessions VALUES(?,?,?)", (digest("old-token"), "old", int(time.time())+60))
        self.client.cookies.set("shruti_session", "old-token")
        self.assert_locked()


class ProviderOwnerTest(unittest.TestCase):
    def test_explicit_owner_identity_never_matches_null_email(self):
        from shruti_backend.config import live_owner_matches
        google = {"id": "account-one", "github_id": None, "email": None}
        other = {"id": "account-two", "github_id": None, "email": None}
        base = replace(Settings.load(), live_enabled=True, live_owner="local:None")
        self.assertFalse(live_owner_matches(base, google))
        self.assertFalse(live_owner_matches(base, other))
        explicit = replace(base, live_owner="account:account-one")
        self.assertTrue(live_owner_matches(explicit, google))
        self.assertFalse(live_owner_matches(explicit, other))
        self.assertFalse(live_owner_matches(replace(explicit, live_enabled=False), google))
        self.assertTrue(live_owner_matches(replace(base, live_owner="github:42"), {"id": "g", "github_id": "42", "email": None}))
        self.assertTrue(live_owner_matches(replace(base, live_owner="local:dev@example.invalid"), {"id": "l", "email": "dev@example.invalid", "github_id": None}))

    def test_readiness_isolation_for_provider_accounts_without_mailbox_alias(self):
        from shruti_backend.db import digest
        with tempfile.TemporaryDirectory() as folder:
            settings = replace(Settings.load(), database=Path(folder) / "isolated.sqlite3",
                               origin="http://localhost:3000", local_auth=True, live_enabled=True,
                               live_owner="local:None", email_auth=False, smtp_host="", smtp_user="",
                               smtp_password="", smtp_from="")
            app = create_app(settings)
            with TestClient(app, base_url=settings.origin) as client:
                with app.state.db.connect(write=True) as c:
                    for uid, token in (("g1", "t1"), ("g2", "t2")):
                        c.execute("INSERT INTO users VALUES(?,NULL,?,NULL,NULL)", (uid, uid))
                        c.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), uid, int(time.time()) + 60))
                client.cookies.set("shruti_session", "t1")
                self.assertFalse(client.get("/api/v1/research/readiness").json()["live_enabled_for_account"])
                app.state.settings = replace(settings, live_owner="account:g1")
                self.assertTrue(client.get("/api/v1/research/readiness").json()["live_enabled_for_account"])
                client.cookies.set("shruti_session", "t2")
                self.assertFalse(client.get("/api/v1/research/readiness").json()["live_enabled_for_account"])
