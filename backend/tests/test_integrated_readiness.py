"""Cross-feature integration, disposable DB, real FFmpeg and mocked provider transport.

All audio and article bytes are synthetic software fixtures, not user content,
human speech, live Sarvam evidence, or performance measurements.
"""
from __future__ import annotations

import base64
import io
import json
import tempfile
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from shruti_backend.config import Settings
from shruti_backend.db import digest
from shruti_backend.foundation import jobs
from shruti_backend.foundation.providers import SarvamAdapter
from shruti_backend.main import create_app
from shruti_backend.studio.materialize import reconcile_one as studio_reconcile
from shruti_backend.transcription.materialize import reconcile_one as transcript_reconcile
from test_voice_comparison import pcm

KEY = "fixture-only-integration-key"
EMAIL = "owner@example.invalid"
PASSWORD = "fixture-only-password"
TEXT = "The fictional council will buy 150 buses."
TRANSLATION = "नगर परिषद 150 बसें खरीदेगी।"


class IntegratedReadinessTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(t.name) / "readiness.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            smtp_host="",
            smtp_user="",
            smtp_from="",
            smtp_password="",
            live_enabled=True,
            live_owner="local:" + EMAIL,
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=20,
            provider_key=KEY,
            preview_model="",
            preview_voice="",
            preview_voice_two="",
            audio_upload_mib=4,
            audio_storage_mib=64,
        )
        # Disable background thread scheduling; invoke the actual shared worker
        # deterministically with ONLY the in-process test transport.
        for name in ("start", "close"):
            p = patch("shruti_backend.main.SharedWorker." + name)
            p.start()
            self.addCleanup(p.stop)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.calls = []
        self.consent = {
            "permits_provider_processing": True,
            "confirms_free_credits_and_no_billing": True,
        }

    def post(self, c, path, data, status=200):
        r = c.post("/api/v1" + path, headers=self.headers, json=data)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def get(self, c, path, status=200, **kwargs):
        r = c.get("/api/v1" + path, **kwargs)
        self.assertEqual(r.status_code, status, r.text[:400] if r.status_code != status else "")
        return r

    def register(self, c, name="owner"):
        self.post(c, "/auth/register", {
            "email": name + "@example.invalid", "name": name,
            "password": PASSWORD, "accepted": True,
        })

    def login(self, c, name="owner"):
        self.post(c, "/auth/login", {"email": name + "@example.invalid", "password": PASSWORD})

    def upload(self, c, workspace, raw):
        r = c.post("/api/v1/audio/upload", headers=self.headers,
                   data={"workspace_id": workspace, "rights_confirmed": "true"},
                   files={"file": ("fixture.wav", raw, "audio/wav")})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["items"][0]

    def drain(self, c, outage=False):
        def handle(req):
            self.assertEqual(req.url.host, "api.sarvam.ai")
            self.assertEqual(req.headers["api-subscription-key"], KEY)
            self.calls.append(req.url.path)
            if outage:
                raise httpx.ReadTimeout("fixture provider outage", request=req)
            if req.url.path == "/text-to-speech":
                body = json.loads(req.content)
                # Intentional different synthetic PCM for cross-feature asset
                # identity and timing checks, NOT actual synthesized voices.
                raw = pcm(200, 0.12, 1.1) if body["speaker"] == "shubh" else pcm(300, 0.08, 1.4)
                return httpx.Response(200, json={"audios": [base64.b64encode(raw).decode()]})
            if req.url.path == "/translate":
                return httpx.Response(200, json={"translated_text": TRANSLATION, "source_language_code": "en-IN"})
            if req.url.path == "/speech-to-text":
                lang = "hi-IN" if b"hi-IN" in req.content else "en-IN"
                return httpx.Response(200, json={"transcript": TRANSLATION if lang == "hi-IN" else TEXT,
                                                  "language_code": lang})
            self.fail("Unexpected provider route: " + req.url.path)
        db = c.app.state.db
        for _ in range(60):
            dispatched = jobs.process_one(db, self.settings, lambda s: SarvamAdapter(
                s, httpx.MockTransport(handle), sleep=lambda _: None
            ))
            a = studio_reconcile(db, self.settings)
            b = transcript_reconcile(db, self.settings)
            if not dispatched and not a and not b:
                return
        self.fail("Jobs failed to converge")

    def test_import_claim_translation_release_restart_and_outage(self):
        with TestClient(create_app(self.settings), base_url=self.settings.origin) as a:
            self.register(a)
            wid = self.post(a, "/workspaces", {"name": "Isolated integration"}, 201)["id"]
            raw_doc = TEXT.encode("utf-8")
            r = a.post("/api/v1/newsroom/imports/documents", headers=self.headers,
                       data={"attribution": "Fictional software fixture", "rights_confirmed": "true"},
                       files={"file": ("fixture.txt", raw_doc, "text/plain")})
            self.assertEqual(r.status_code, 201, r.text)
            doc = r.json()
            did = doc["id"]
            extraction = doc["extractions"][0]
            self.assertEqual(doc["sha256"], digest(raw_doc))
            story = self.post(a, "/newsroom/imports/" + did + "/story", {
                "extraction_id": extraction["id"], "title": "Fictional integration",
                "source_language": "en-IN", "target_languages": ["hi-IN"],
                "reviewed_text": extraction["text"], "confirms_reviewed_extraction": True,
                "rights_confirmed": True,
            }, 201)
            sid = story["id"]
            base = "/newsroom/stories/" + sid
            intel = base + "/intelligence"
            source = story["source"]
            pin = {"source_version": source["version"], "source_checksum": source["checksum"]}
            self.post(a, intel + "/extract", pin)
            claims = self.get(a, intel).json()["claims"]
            claim = next(c for c in claims if c["original"]["normalized"] == "150")
            self.post(a, intel + "/claims/" + claim["id"] + "/review", {
                "expected_review_version": 0, "decision": "accepted"
            })
            source = self.post(a, intel + "/apply", {
                **pin, "claim_ids": [claim["id"]], "confirms_editorial_review": True
            })["source"]
            self.post(a, base + "/sources/approve", {"version": source["version"],
                "checksum": source["checksum"], "confirms_approved_source_and_claims": True})
            trans_body = {
                "source_version": source["version"], "source_checksum": source["checksum"],
                "languages": ["hi-IN"], "idempotency_key": "integration-translation", **self.consent
            }
            item = self.post(a, base + "/translate", trans_body, 202)["items"][0]
            eid = item["id"]
            self.drain(a)
            path = "/newsroom/editions/" + eid
            edition = self.post(a, path + "/materialize", {})
            segments = edition["revision"]["payload"]["segments"]
            self.assertEqual(len(segments), 1)
            claim_key = source["payload"]["segments"][0]["claims"][0]["key"]
            segments[0]["bindings"] = {claim_key: "150"}
            patched = a.patch("/api/v1" + path, headers=self.headers, json={
                "expected_version": edition["revision"]["version"], "segments": segments, "glossary": []
            })
            self.assertEqual(patched.status_code, 200, patched.text)
            edition = patched.json()
            edition = self.post(a, path + "/approve", {
                "version": edition["revision"]["version"], "checksum": edition["revision"]["checksum"],
                "confirms_translation_and_claim_fidelity": True
            })
            g = self.post(a, path + "/generate", {
                "version": edition["revision"]["version"], "checksum": edition["revision"]["checksum"],
                "model": "bulbul:v3", "voice": "shubh",
                "idempotency_key": "integration-generation", **self.consent
            }, 202)["generations"][0]
            self.drain(a)
            self.post(a, path + "/verify", {
                "generation_id": g["id"], "idempotency_key": "integration-verification", **self.consent
            }, 202)
            self.drain(a)
            g = self.get(a, path).json()["generations"][0]
            v = g["verifications"][0]
            self.assertEqual(v["status"], "completed", v)
            self.assertEqual(v["transcript"], TRANSLATION)
            audio = self.get(a, "/audio/" + g["assembled_asset"] + "/download").content
            plan = self.post(a, base + "/production-release-plan", {"languages": ["hi-IN"]})
            self.assertFalse(plan["ready"])
            # Tests exercise the explicit consent route only. No real listening
            # verdict is produced by these synthetic transport fixtures.
            approval_body = {
                "generation_id": g["id"], "verification_id": v["id"],
                "audio_checksum": g["audio_checksum"], "transcript_checksum": v["transcript_checksum"],
                "decision": "approved", "confirms_listened_to_exact_audio": True,
                "confirms_claim_and_pronunciation_review": True,
                "note": "Software fixture approval only; not human speech evidence"
            }
            self.post(a, path + "/listen-review", approval_body, 403)
            invitation = self.post(a, base + "/invites", {"role":"reviewer","confirms_private_story_access":True}, 201)
            with TestClient(create_app(self.settings), base_url=self.settings.origin) as reviewer:
                self.register(reviewer, "independent-reviewer")
                self.post(reviewer, "/newsroom/invites/claim", {"code":invitation["code"]})
                self.post(reviewer, path + "/listen-review", approval_body, 409)
                reviewed_audio = self.get(reviewer, path + "/generations/" + g["id"] + "/review-audio").content
                self.assertEqual(reviewed_audio, audio)
                self.post(reviewer, path + "/listen-review", approval_body)
            plan = self.post(a, base + "/production-release-plan", {"languages": ["hi-IN"]})
            self.assertTrue(plan["ready"], plan["blockers"])
            release = self.post(a, base + "/production-releases", {
                "languages": ["hi-IN"], "approval_checksum": plan["approval_checksum"],
                "confirm": True
            }, 201)
            rid = release["id"]
            packaged = self.get(a, "/releases/" + rid + "/download").content
            with zipfile.ZipFile(io.BytesIO(packaged)) as archive:
                root = "editions/01-hi-IN/"
                self.assertEqual(archive.read(root + "narration.wav"), audio)
                self.assertIn("150", archive.read(root + "transcript.txt").decode())
                self.assertEqual(json.loads(archive.read(root + "verification.json"))["review"]["decision"], "approved")
            outage = self.post(a, "/jobs/submit", {
                "workspace_id": wid, "idempotency_key": "integration-outage",
                "input": {"operation": "translation", "text": "A distinct outage fixture.",
                          "source_language": "en-IN", "target_language": "hi-IN"},
                **self.consent
            }, 202)
            jid = outage["id"]
            self.drain(a, outage=True)
            failed = self.get(a, "/jobs/" + jid).json()
            self.assertEqual(failed["status"], "failed")
            self.assertTrue(failed["outcome_unknown"])
            self.assertIsNone(failed["output_ref"])
            self.assertNotIn(KEY, json.dumps(failed))

        # Fresh app instance, fresh authenticated session, same durable database.
        with TestClient(create_app(self.settings), base_url=self.settings.origin) as a:
            self.login(a)
            self.assertEqual(self.get(a, "/newsroom/imports/" + did + "/download").content, raw_doc)
            self.assertEqual(self.get(a, "/releases/" + rid + "/download").content, packaged)
            self.assertEqual(self.get(a, "/audio/" + g["assembled_asset"] + "/download").content, audio)
            self.assertEqual(self.get(a, "/jobs/" + jid).json()["status"], "failed")
            self.drain(a, outage=True)
            self.assertEqual(self.calls, ["/translate", "/text-to-speech", "/speech-to-text", "/translate"])
            with TestClient(create_app(self.settings), base_url=self.settings.origin) as b:
                self.register(b, "outsider")
                for p in ("/newsroom/imports/" + did, "/newsroom/stories/" + sid,
                          path, "/audio/" + g["assembled_asset"], "/releases/" + rid + "/download",
                          "/jobs/" + jid):
                    self.get(b, p, 404)

    def test_stage_rejects_other_operation_without_reservation(self):
        settings = replace(self.settings, foundation_operations=("speech_recognition",))
        with TestClient(create_app(settings), base_url=settings.origin) as client:
            self.register(client)
            wid = self.post(client, "/workspaces", {"name": "Scoped fixture"}, 201)["id"]
            self.post(client, "/jobs/submit", {
                "workspace_id":wid, "idempotency_key":"scope-rejected",
                "input":{"operation":"translation", "text":"Scope fixture.", "source_language":"en-IN", "target_language":"hi-IN"},
                **self.consent,
            }, 403)
            with client.app.state.db.connect() as conn:
                self.assertEqual(jobs.reserved_calls(conn), 0)

    def test_two_voice_materialization_library_comparison_edit_and_transcript(self):
        with TestClient(create_app(self.settings), base_url=self.settings.origin) as a:
            self.register(a)
            wid = self.post(a, "/workspaces", {"name": "Isolated media flow"}, 201)["id"]
            original = pcm(180, 0.15, 2)
            uploaded = self.upload(a, wid, original)
            uid = uploaded["id"]
            self.assertEqual(self.get(a, "/audio/" + uid + "/download").content, original)
            self.assertEqual(self.get(a, "/audio/" + uid + "/stream", 206, headers={"Range": "bytes=0-31"}).content, self.get(a, "/audio/" + uid + "/stream").content[:32])

            s = self.post(a, "/studio/scripts", {
                "workspace_id": wid, "title": "Fixture script", "model": "bulbul:v3",
                "segments": [{"text": TEXT, "language": "en-IN", "voice": "shubh"}]
            }, 201)
            g = self.post(a, "/studio/generate-batch", {
                "script_id": s["id"], "version": s["revision"]["version"], "voices": ["shubh", "ritu"],
                "idempotency_key": "integration-two-voices", **self.consent
            }, 202)["items"]
            self.drain(a)
            output = [self.get(a, "/studio/generations/" + n["id"]).json() for n in g]
            self.assertTrue(all(n["status"] == "completed" for n in output), output)
            assets = [n["assembled_asset"] for n in output]
            self.assertNotEqual(self.get(a, "/audio/" + assets[0] + "/download").content,
                                self.get(a, "/audio/" + assets[1] + "/download").content)
            report = self.post(a, "/comparison/run", {
                "inputs": [{"asset_id": x} for x in assets], "title": "Isolated PCM comparison", "mode": "ai_ai"
            }, 201)
            self.assertNotEqual(report["pairs"][0]["acoustic"]["duration_ms"]["delta"], 0)
            edit = self.post(a, "/audio/edit", {
                "asset_id": uid, "operation": "trim", "start_ms": 100, "end_ms": 800,
                "crossfade_ms": 0, "confirm_rights": True, "disclose_edit": True
            }, 201)["outputs"][0]
            self.assertEqual(edit["duration_ms"], 700)
            self.assertEqual(edit["parent"], uid)
            self.assertEqual(self.get(a, "/audio/" + uid + "/download").content, original)
            self.assertNotEqual(self.get(a, "/audio/" + edit["id"] + "/download").content, original)
            transcript = self.post(a, "/transcription/jobs", {
                "asset_id": uid, "language": "en-IN", "mode": "transcribe", "timestamp_granularity": "word",
                "idempotency_key": "integration-uploaded-asr", **self.consent
            }, 202)
            self.drain(a)
            t = self.get(a, "/transcription/jobs/" + transcript["id"]).json()
            self.assertEqual(t["status"], "completed", t)
            self.assertEqual(self.get(a, "/transcripts/" + t["transcript_id"]).json()["revision"]["text"], TEXT)
            self.assertEqual(self.calls, ["/text-to-speech", "/text-to-speech", "/speech-to-text"])
