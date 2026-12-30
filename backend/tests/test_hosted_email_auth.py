"""Exercise real PostgreSQL account lifecycle and TLS SMTP delivery offline.

The SMTP server accepts only synthetic fixture authentication, captures message
bytes in RAM, and never relays. No provider, remote database or real mailbox.
"""
import base64
import os
import re
import socketserver
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
import uuid
from dataclasses import replace
from email import policy
from email.parser import BytesParser
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch

from fastapi.testclient import TestClient
from migrate_postgres import migrate
from shruti_backend.config import Settings
from shruti_backend.db import digest
from shruti_backend.main import create_app
from shruti_backend.postgres import PostgresDatabase


class CaptureSMTP(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, cert, key):
        super().__init__(("127.0.0.1", 0), MailHandler)
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.load_cert_chain(cert, key)
        self.messages = []

    def get_request(self):
        conn, address = super().get_request()
        try:
            return self.tls.wrap_socket(conn, server_side=True), address
        except Exception:
            conn.close()
            raise


class MailHandler(socketserver.StreamRequestHandler):
    def reply(self, line):
        self.wfile.write(line + b"\r\n")

    def handle(self):
        self.request.settimeout(10)
        self.reply(b"220 local fixture only")
        authenticated = False
        while line := self.rfile.readline(65536):
            command = line.strip()
            upper = command.upper()
            if upper.startswith(b"EHLO "):
                self.reply(b"250-local-fixture")
                self.reply(b"250 AUTH PLAIN")
            elif upper.startswith(b"AUTH PLAIN "):
                expected = b"\0fixture-user\0fixture-password"
                authenticated = base64.b64decode(command.split()[2]) == expected
                self.reply(b"235 authenticated" if authenticated else b"535 invalid fixture authentication")
            elif upper.startswith((b"MAIL FROM:", b"RCPT TO:")) and authenticated:
                self.reply(b"250 OK")
            elif upper == b"DATA" and authenticated:
                self.reply(b"354 finish with dot")
                lines = []
                while item := self.rfile.readline(65536):
                    if item == b".\r\n":
                        break
                    if item.startswith(b".."):
                        item = item[1:]
                    lines.append(item)
                self.server.messages.append(b"".join(lines))
                self.reply(b"250 captured only")
            elif upper == b"QUIT":
                self.reply(b"221 bye")
                break
            elif upper == b"RSET":
                self.reply(b"250 OK")
            else:
                self.reply(b"500 unsupported fixture command")


@unittest.skipUnless(os.getenv("SHRUTI_TEST_POSTGRES_DSN"), "disposable PostgreSQL required")
class VerifiedHostedAccount(unittest.TestCase):
    def test_verified_account_recovery_expiry_and_workspace_isolation(self):
        dsn = os.environ["SHRUTI_TEST_POSTGRES_DSN"]
        # Test only local disposable database endpoints, never Supabase.
        if urlsplit(dsn).hostname not in ("localhost", "127.0.0.1", "::1"):
            self.fail("Refusing non-loopback PostgreSQL for the hosted email test.")
        schema = "test_" + uuid.uuid4().hex
        migrate(dsn, schema, ssl=False)
        self.addCleanup(self.drop_schema, dsn, schema)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cert, key = Path(tmp.name) / "fixture.crt", Path(tmp.name) / "fixture.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
                        "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
        mail = CaptureSMTP(str(cert), str(key))
        thread = threading.Thread(target=mail.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(mail.server_close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(mail.shutdown)
        self.enterContext(patch.dict(os.environ, {"SSL_CERT_FILE": str(cert)}))
        settings = Settings(database=Path(tmp.name) / "unused.sqlite3", origin="https://testserver",
                            github_id="", github_secret="", local_auth=False, live_owner="",
                            live_enabled=False, tts_cap=0, asr_cap=0, smtp_host="127.0.0.1",
                            smtp_port=mail.server_address[1], smtp_user="fixture-user",
                            smtp_password="fixture-password", smtp_from="auth@example.invalid",
                            smtp_ssl=True, email_auth=True, postgres_dsn=dsn, postgres_schema=schema,
                            hosted_verified_accounts=True,
                            hosted_verified_email_allowlist=("editor@fictional-newsroom.com", "desk@fictional-newsroom.com"))
        def factory():
            return PostgresDatabase(dsn, schema, ssl_required=False)
        def app(s=settings):
            return create_app(s, database_factory=factory)
        h = {"Origin": settings.origin, "X-Shruti-Request": "1"}
        def post(client, path, **json):
            return client.post("/api/v1/auth/" + path, headers=h, json=json)
        def code(email, subject):
            msg = BytesParser(policy=policy.default).parsebytes(mail.messages[-1])
            self.assertEqual(str(msg["To"]), email)
            self.assertIn(subject, str(msg["Subject"]))
            match = re.search(r"\b[0-9]{6}\b", msg.get_body().get_content())
            self.assertIsNotNone(match, "Fixture email code missing")
            return match.group()
        email = "editor@fictional-newsroom.com"
        password = "fixture-only-old-password"
        new_password = "fixture-only-new-password"
        with TestClient(app(), base_url=settings.origin) as a, TestClient(app(), base_url=settings.origin) as b:
            discovery = a.get("/api/v1/auth/session").json()
            self.assertTrue(discovery["emailVerificationRequired"])
            self.assertFalse(discovery["hostedPublicPreview"])
            self.assertIsNone(discovery["sessionKind"])
            self.assertEqual(post(a, "register", name="Uninvited fixture", email="other@fictional-newsroom.com", password=password, accepted=True).status_code, 403)
            self.assertEqual(len(mail.messages), 0)
            r = post(a, "register", name="Synthetic editor", email=email, password=password, accepted=True)
            self.assertEqual(r.status_code, 202)
            otp = code(email, "sign-in")
            self.assertNotIn(otp, r.text)
            self.assertIn("Secure", r.headers["set-cookie"])
            self.assertIn("HttpOnly", r.headers["set-cookie"])
            self.assertEqual(a.get("/api/v1/workspace").status_code, 401)
            self.assertEqual(post(b, "otp/verify", code=otp).status_code, 400)
            self.assertEqual(post(a, "otp/verify", code=otp).status_code, 200)
            self.assertEqual(post(a, "otp/verify", code=otp).status_code, 400)
            identity = a.get("/api/v1/auth/session").json()
            self.assertEqual(identity["sessionKind"], "verified_account")
            self.assertEqual(identity["user"]["email"], email)
            uid = identity["user"]["id"]
            story = a.post("/api/v1/newsroom/stories", headers=h, json={"title":"Synthetic report",
                "source_language":"en-IN","target_languages":["en-IN"],"segments":[{"key":"s1","text":"Fictional 150 books.","claims":[]}],"rights_confirmed":True})
            self.assertEqual(story.status_code, 201)
            story_path = "/api/v1/newsroom/stories/" + story.json()["id"]
            self.assertEqual(a.get(story_path).status_code, 200)
            self.assertEqual(b.get(story_path).status_code, 401)
            self.assertFalse(a.get("/api/v1/capabilities").json()["live_enabled_for_account"])
            self.assertEqual(post(b, "login", email=email, password=password).status_code, 202)
            self.assertEqual(post(b, "otp/verify", code=code(email, "sign-in")).status_code, 200)
            self.assertEqual(b.get(story_path).status_code, 200)
            self.assertEqual(post(a, "password-reset/start", email=email).status_code, 202)
            reset = code(email, "password reset")
            self.assertEqual(post(b, "password-reset/complete", code=reset, password=new_password).status_code, 400)
            self.assertEqual(post(a, "password-reset/complete", code=reset, password=new_password).status_code, 200)
            self.assertEqual(b.get(story_path).status_code, 401)
            self.assertEqual(post(a, "password-reset/complete", code=reset, password=new_password).status_code, 400)
            self.assertEqual(post(a, "login", email=email, password=password).status_code, 401)
            self.assertEqual(post(a, "login", email=email, password=new_password).status_code, 202)
            self.assertEqual(post(a, "otp/verify", code=code(email, "sign-in")).status_code, 200)
            self.assertEqual(a.get("/api/v1/auth/session").json()["user"]["id"], uid)
            second_email = "desk@fictional-newsroom.com"
            self.assertEqual(post(b, "register", name="Separate synthetic desk", email=second_email, password=password, accepted=True).status_code, 202)
            self.assertEqual(post(b, "otp/verify", code=code(second_email, "sign-in")).status_code, 200)
            self.assertNotEqual(b.get("/api/v1/auth/session").json()["user"]["id"], uid)
            self.assertEqual(b.get(story_path).status_code, 404)
            self.assertFalse(b.get("/api/v1/hosted-voice").json()["enabled"])
            cookie = a.cookies.get("shruti_session")
        with self.assertRaisesRegex(ValueError, "Hosted verified accounts require"):
            app(replace(settings, hosted_public_preview=True))
        with self.assertRaisesRegex(ValueError, "Hosted verified accounts require"):
            app(replace(settings, smtp_password=""))
        with TestClient(app(replace(settings, hosted_verified_email_allowlist=("another@fictional-newsroom.com",))), base_url=settings.origin) as removed:
            removed.cookies.set("shruti_session", cookie)
            self.assertEqual(removed.get(story_path).status_code, 401)
        # Same session remains valid across a fresh application; server-side
        # expiry, not a cooperative client, removes access.
        with TestClient(app(), base_url=settings.origin) as restarted:
            restarted.cookies.set("shruti_session", cookie)
            self.assertEqual(restarted.get(story_path).status_code, 200)
            with factory().connect(write=True) as c:
                c.execute("UPDATE sessions SET expires=? WHERE digest=?", (int(time.time())-1, digest(cookie)))
            self.assertEqual(restarted.get(story_path).status_code, 401)
            self.assertIsNone(restarted.get("/api/v1/auth/session").json()["sessionKind"])
        # A temporary guest entering the same address is never that account.
        preview = replace(settings, hosted_public_preview=True, hosted_verified_accounts=False)
        with TestClient(app(preview), base_url=settings.origin) as guest:
            result = post(guest, "preview", email=email, newsroom_name="Fictional newsroom", role="editor", consent=True)
            self.assertEqual(result.status_code, 201)
            self.assertFalse(result.json()["email_verified"])
            identity = guest.get("/api/v1/auth/session").json()
            self.assertEqual(identity["sessionKind"], "temporary_guest")
            self.assertIsNone(identity["user"]["email"])
            self.assertNotEqual(identity["user"]["id"], uid)
            self.assertEqual(guest.get(story_path).status_code, 404)
            self.assertEqual(len(mail.messages), 5)
            guest_cookie = guest.cookies.get("shruti_session")
        with TestClient(app(), base_url=settings.origin) as disabled_preview:
            disabled_preview.cookies.set("shruti_session", guest_cookie)
            self.assertIsNone(disabled_preview.get("/api/v1/auth/session").json()["user"])
            self.assertEqual(disabled_preview.get(story_path).status_code, 401)

    @staticmethod
    def drop_schema(dsn, schema):
        import psycopg
        from psycopg import sql
        with psycopg.connect(dsn) as c:
            c.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
