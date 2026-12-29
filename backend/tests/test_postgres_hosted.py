import os
import io
import wave
import unittest
import uuid
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from migrate_postgres import migrate, schema_sql, SCHEMA_FILE
from shruti_backend.config import Settings
from shruti_backend.main import create_app
from shruti_backend.postgres import PostgresDatabase, translate


class SqlCompatibility(unittest.TestCase):
    def test_checked_in_schema_is_current(self):
        self.assertEqual(SCHEMA_FILE.read_text(encoding="utf-8"), schema_sql())

    def test_placeholders_and_fixed_compatibility_rules(self):
        self.assertEqual(translate("SELECT '?', ?"), "SELECT '?', %s")
        self.assertIn("ON CONFLICT DO NOTHING", translate("INSERT OR IGNORE INTO users VALUES(?)"))
        self.assertIn("strpos(", translate("SELECT instr(a,b)"))


@unittest.skipUnless(os.getenv("SHRUTI_TEST_POSTGRES_DSN"), "disposable PostgreSQL required")
class HostedPostgresTest(unittest.TestCase):
    def test_isolated_guest_and_restart(self):
        dsn = os.environ["SHRUTI_TEST_POSTGRES_DSN"]
        schema = "test_" + uuid.uuid4().hex
        migrate(dsn, schema, ssl=False)
        settings = replace(Settings.load(), origin="https://testserver", postgres_dsn=dsn,
            postgres_schema=schema, hosted_guest_code="test-only-guest-code-with-24-characters",
            hosted_guest_limit=2, provider_key="must-not-be-usable", foundation_enabled=True)
        def factory():
            return PostgresDatabase(dsn, schema, ssl_required=False)
        def new_app():
            return create_app(settings, database_factory=factory)
        headers = {"Origin": settings.origin, "X-Shruti-Request": "1"}
        def guest(client):
            return client.post("/api/v1/auth/guest", headers=headers,
                json={"code":settings.hosted_guest_code,"consent":True})
        try:
            with TestClient(new_app(), base_url=settings.origin) as first:
                self.assertEqual(first.get("/api/v1/ready").json()["database_engine"], "postgresql")
                self.assertEqual(guest(first).status_code,200)
                u = first.get("/api/v1/auth/session").json()["user"]["id"]
                self.assertTrue(u)
                workspace = first.post("/api/v1/workspaces", headers=headers, json={"name":"Test newsroom"})
                self.assertEqual(workspace.status_code,201,workspace.text)
                buf=io.BytesIO()
                with wave.open(buf,"wb") as w:
                    w.setparams((1,2,16000,16000,"NONE","not compressed"))
                    w.writeframes(b"\x00\x00"*16000)
                raw=buf.getvalue()
                response = first.post("/api/v1/audio/upload",headers=headers,
                    data={"workspace_id":workspace.json()["id"],"rights_confirmed":"true","declared_source":"uploaded"},
                    files=[("files",("fixture.wav",raw,"audio/wav"))])
                self.assertIn(response.status_code,(200,201),response.text)
                aid=response.json()["items"][0]["id"]
                audio_url="/api/v1/audio/"+aid+"/download"
                self.assertEqual(first.get(audio_url).content,raw)
                self.assertEqual(first.get(audio_url,headers={"Range":"bytes=0-43"}).content,raw[:44])
                analysis=first.post("/api/v1/anatomy/analyze",headers=headers,json={"asset_id":aid})
                self.assertEqual(analysis.status_code,200,analysis.text)
                story=first.post("/api/v1/newsroom/stories",headers=headers,json={"title":"Fictional article","source_language":"en-IN","target_languages":["en-IN"],"segments":[{"key":"s1","text":"The fictional library bought 150 books.","claims":[]}],"rights_confirmed":True})
                self.assertIn(story.status_code,(200,201),story.text)
                story_url="/api/v1/newsroom/stories/"+story.json()["id"]
                cookie = first.cookies.get("shruti_session")
            with TestClient(new_app(), base_url=settings.origin) as second:
                self.assertEqual(guest(second).status_code,200)
                self.assertNotEqual(second.get("/api/v1/auth/session").json()["user"]["id"],u)
                self.assertEqual(second.get(audio_url).status_code,404)
                self.assertEqual(second.get(story_url).status_code,404)
                second.cookies.clear()
                self.assertEqual(guest(second).status_code,429)
                second.cookies.set("shruti_session",cookie)
                self.assertEqual(second.get("/api/v1/auth/session").json()["user"]["id"],u)
                self.assertEqual(second.get(audio_url).content,raw)
                self.assertEqual(second.get(story_url).json()["id"],story.json()["id"])
        finally:
            import psycopg
            from psycopg import sql
            with psycopg.connect(dsn) as conn:
                conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
