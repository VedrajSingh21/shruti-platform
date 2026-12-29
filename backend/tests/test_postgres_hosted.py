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
    def test_bounded_hosted_voice_trial_never_repeats_or_exceeds_global_budget(self):
        from unittest.mock import patch
        from concurrent.futures import ThreadPoolExecutor
        import time
        from shruti_backend.hosted_voice_trial import KEY_ENV
        from shruti_backend.foundation.providers import Result
        from shruti_backend.foundation.contracts import TTS, ASR
        from shruti_backend.provider import ProviderResult, ProviderError
        dsn=os.environ["SHRUTI_TEST_POSTGRES_DSN"]
        schema="test_"+uuid.uuid4().hex
        migrate(dsn,schema,ssl=False)
        settings=replace(Settings.load(),origin="https://testserver",postgres_dsn=dsn,postgres_schema=schema,hosted_public_preview=True,hosted_guest_limit=5)
        def factory(): return PostgresDatabase(dsn,schema,ssl_required=False)
        app=create_app(settings,database_factory=factory)
        calls=[]
        f=io.BytesIO()
        with wave.open(f,"wb") as w:
            w.setparams((1,2,16000,16000,"NONE","not compressed"));w.writeframes(b"\x00\x00"*16000)
        actual=f.getvalue()
        class TestProvider:
            def __init__(self,settings): self.key=settings.provider_key
            def close(self): pass
            def execute(self,op,raw,job_id,**kw):
                calls.append(op.operation)
                receipt=ProviderResult("test-receipt",1,[],None)
                if isinstance(op,TTS):
                    time.sleep(0.25)
                    if op.text=="unknown outcome":raise ProviderError("tts",kind="timeout",outcome_unknown=True)
                    return Result("generated_audio","audio/wav",actual,receipt)
                assert isinstance(op,ASR) and raw.startswith(b"RIFF")
                return Result("transcript","application/json",{"transcript":"Fictional 150 books."},receipt)
        app.state.hosted_voice_provider_factory=TestProvider
        h={"Origin":settings.origin,"X-Shruti-Request":"1"}
        def launch(c):
            return c.post("/api/v1/auth/preview",headers=h,json={"email":"trial@fictional-newsroom.com","newsroom_name":"Fictional tests","role":"reviewer","consent":True})
        body={"text":"Fictional 150 books.","language":"en-IN","permits_provider_processing":True}
        try:
            with patch.dict(os.environ,{KEY_ENV:"fixture-secret-never-public"}),TestClient(app,base_url=settings.origin) as a,TestClient(app,base_url=settings.origin) as b,TestClient(app,base_url=settings.origin) as c:
                self.assertEqual(a.get("/api/v1/hosted-voice").status_code,401)
                self.assertEqual(launch(a).status_code,201)
                self.assertTrue(a.get("/api/v1/hosted-voice").json()["enabled"])
                self.assertFalse(a.get("/api/v1/capabilities").json()["live_enabled_for_account"])
                self.assertEqual(a.post("/api/v1/hosted-voice/generate",headers=h,json={**body,"permits_provider_processing":False}).status_code,422)
                self.assertEqual(a.post("/api/v1/hosted-voice/generate",headers=h,json={**body,"text":"a"*121}).status_code,422)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    both=list(pool.map(lambda _:a.post("/api/v1/hosted-voice/generate",headers=h,json=body),range(2)))
                self.assertTrue(all(x.status_code==200 for x in both))
                r=next(x for x in both if x.json()["state"]=="completed")
                self.assertEqual(calls,["speech_generation"])
                self.assertNotIn("fixture-secret",r.text)
                asset=r.json()["asset_id"]
                self.assertEqual(a.get("/api/v1/audio/"+asset+"/download").content,actual)
                replay=a.post("/api/v1/hosted-voice/generate",headers=h,json=body)
                self.assertEqual(replay.json(),r.json());self.assertEqual(calls,["speech_generation"])
                self.assertEqual(a.post("/api/v1/hosted-voice/generate",headers=h,json={**body,"text":"different"}).status_code,409)
                asr=a.post("/api/v1/hosted-voice/transcribe",headers=h,json={"permits_provider_processing":True})
                self.assertEqual(asr.status_code,200,asr.text);self.assertEqual(asr.json()["state"],"completed")
                self.assertEqual(asr.json()["transcript"],"Fictional 150 books.")
                self.assertEqual(a.post("/api/v1/hosted-voice/transcribe",headers=h,json={"permits_provider_processing":True}).json(),asr.json())
                self.assertEqual(calls,["speech_generation","speech_recognition"])
                self.assertEqual(launch(b).status_code,201)
                self.assertEqual(b.get("/api/v1/audio/"+asset+"/download").status_code,404)
                self.assertIsNone(b.get("/api/v1/hosted-voice").json()["tts"])
                unknown={**body,"text":"unknown outcome"}
                r=b.post("/api/v1/hosted-voice/generate",headers=h,json=unknown)
                self.assertEqual(r.status_code,504)
                self.assertEqual(r.json()["state"],"unknown")
                self.assertEqual(b.post("/api/v1/hosted-voice/generate",headers=h,json=unknown).json()["state"],"unknown")
                self.assertEqual(len(calls),3)
                with factory().connect(write=True) as db:
                    # 3 + 2 already reserved. Seed 14 fixture credits to test
                    # the real global transaction budget without provider calls.
                    for i in range(7):
                        db.execute("INSERT INTO hosted_voice_trials(owner,operation,id,workspace,fingerprint,language,reserved_credits,state,created) VALUES(?,?,?,?,?,'en-IN',2,'failed',0)",(f"fixture-{i}","tts",f"fixture-{i}","fixture","fixture"))
                self.assertEqual(launch(c).status_code,201)
                self.assertEqual(c.post("/api/v1/hosted-voice/generate",headers=h,json=body).status_code,429)
                self.assertEqual(len(calls),3)
                self.assertEqual(a.get("/api/v1/hosted-voice").json()["remaining_reserved_credits"],1)
        finally:
            import psycopg
            from psycopg import sql
            with psycopg.connect(dsn) as conn:
                conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

    def test_public_preview_stores_consented_details_not_email_identity(self):
        dsn=os.environ["SHRUTI_TEST_POSTGRES_DSN"]
        schema="test_"+uuid.uuid4().hex
        migrate(dsn,schema,ssl=False)
        settings=replace(Settings.load(), origin="https://testserver",postgres_dsn=dsn,postgres_schema=schema,
            hosted_public_preview=True,hosted_guest_limit=2,hosted_guest_code="")
        app=create_app(settings,database_factory=lambda:PostgresDatabase(dsn,schema,ssl_required=False))
        headers={"Origin":settings.origin,"X-Shruti-Request":"1"}
        body={"email":"same@fictional-newsroom.com","newsroom_name":"Fictional desk","role":"reporter","consent":True}
        def launch(c,payload=body):
            return c.post("/api/v1/auth/preview",headers=headers,json=payload)
        try:
            with TestClient(app,base_url=settings.origin) as a:
                self.assertTrue(a.get("/api/v1/auth/session").json()["hostedPublicPreview"])
                self.assertFalse(a.get("/api/v1/auth/session").json()["hostedGuestConfigured"])
                self.assertEqual(launch(a,{**body,"consent":False}).status_code,400)
                self.assertEqual(launch(a,{**body,"email":"invalid"}).status_code,400)
                self.assertEqual(launch(a,{**body,"email":"fake@mailinator.com"}).status_code,400)
                self.assertEqual(launch(a,{}).status_code,422)
                self.assertEqual(launch(a,{**body,"role":""}).status_code,422)
                ready=launch(a)
                self.assertEqual(ready.status_code,201,ready.text)
                self.assertFalse(ready.json()["email_verified"])
                self.assertIn("Max-Age=86400",ready.headers["set-cookie"])
                self.assertIn("Secure",ready.headers["set-cookie"])
                who=a.get("/api/v1/auth/session").json()["user"]
                self.assertIsNone(who["email"])
                self.assertEqual(a.get("/api/v1/workspaces").json()["items"][0]["name"],"Preview newsroom")
                story=a.post("/api/v1/newsroom/stories",headers=headers,json={"title":"Private fictional story","source_language":"en-IN","target_languages":["en-IN"],"segments":[{"key":"s1","text":"Fictional report of 150 books.","claims":[]}],"rights_confirmed":True})
                self.assertEqual(story.status_code,201,story.text)
                self.assertEqual(launch(a).status_code,409)
                with TestClient(app,base_url=settings.origin) as b:
                    other=launch(b)
                    self.assertEqual(other.status_code,201,other.text)
                    other_user=b.get("/api/v1/auth/session").json()["user"]
                    self.assertNotEqual(who["id"],other_user["id"])
                    self.assertIsNone(other_user["email"])
                    self.assertNotEqual(ready.json()["workspace_id"],other.json()["workspace_id"])
                    self.assertEqual(b.get("/api/v1/newsroom/stories/"+story.json()["id"]).status_code,404)
                    self.assertFalse(b.get("/api/v1/capabilities").json()["live_enabled_for_account"])
                    with PostgresDatabase(dsn,schema,ssl_required=False).connect() as c:
                        metadata=c.execute("SELECT owner,email,newsroom_name,role,email_verified FROM hosted_preview_onboarding").fetchall()
                        self.assertEqual(len(metadata),2)
                        self.assertEqual({x["email"] for x in metadata},{body["email"]})
                        self.assertEqual({x["newsroom_name"] for x in metadata},{body["newsroom_name"]})
                        self.assertEqual({x["role"] for x in metadata},{body["role"]})
                        self.assertFalse(any(x["email_verified"] for x in metadata))
                    self.assertEqual(b.delete("/api/v1/auth/preview/onboarding",headers=headers).status_code,200)
                    b.cookies.clear()
                    self.assertEqual(launch(b).status_code,429)
            db=PostgresDatabase(dsn,schema,ssl_required=False)
            from shruti_backend import preview_onboarding
            with db.connect(write=True) as c:
                self.assertEqual(c.execute("SELECT count(*) FROM users WHERE email IS NOT NULL").fetchone()[0],0)
                self.assertEqual(c.execute("SELECT count(*) FROM hosted_preview_onboarding").fetchone()[0],1)
                row=c.execute("SELECT owner FROM hosted_preview_onboarding").fetchone()
                self.assertEqual(row["owner"],who["id"])
                c.execute("UPDATE hosted_preview_onboarding SET expires_at=0")
                preview_onboarding.purge_expired(c)
                self.assertEqual(c.execute("SELECT count(*) FROM hosted_preview_onboarding").fetchone()[0],0)
                self.assertEqual(c.execute("SELECT count(*) FROM news_stories").fetchone()[0],1)
        finally:
            import psycopg
            from psycopg import sql
            with psycopg.connect(dsn) as c:
                c.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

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
                changed=first.post(story_url+"/sources",headers=headers,json={"title":"Fictional article","expected_version":1,"reason":"Editorial source correction","rights_confirmed":True,"segments":[{"key":"s1","text":"The fictional library bought 175 books.","claims":[{"key":"books","kind":"number","value":"175","excerpt":"175"}]}]})
                self.assertEqual(changed.status_code,201,changed.text)
                self.assertEqual(changed.json()["story"],first.get(story_url).json())
                self.assertEqual(changed.json()["story"]["source"]["version"],2)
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
                self.assertEqual(second.get(story_url).json()["source"]["payload"]["segments"][0]["text"],"The fictional library bought 175 books.")
        finally:
            import psycopg
            from psycopg import sql
            with psycopg.connect(dsn) as conn:
                conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
