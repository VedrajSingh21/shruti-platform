"""Shared foundation contract and failure tests. All transports are fixtures."""

from __future__ import annotations

import base64
import json
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from shruti_backend.config import Settings
from shruti_backend.db import Database
from shruti_backend.foundation import jobs
from shruti_backend.foundation.providers import SarvamAdapter
from shruti_backend.main import create_app
from test_platform import tone

# Fixture data is synthetic, and the key/model/voice strings are not real credentials.
FIXTURE_KEY = "fixture-only-sarvam-token"
FIXTURE_MODEL = "fixture-private-model"
FIXTURE_VOICE = "fixture-private-voice"
PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"


class FoundationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(directory.name) / "foundation.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            smtp_host="",
            smtp_user="",
            smtp_password="",
            smtp_from="",
            live_enabled=True,
            live_owner="local:owner@example.invalid",
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=20,
            provider_key=FIXTURE_KEY,
            preview_model=FIXTURE_MODEL,
            preview_voice=FIXTURE_VOICE,
        )
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.start_patch = patch("shruti_backend.main.SharedWorker.start")
        self.start_patch.start()
        self.addCleanup(self.start_patch.stop)
        self.close_patch = patch("shruti_backend.main.SharedWorker.close")
        self.close_patch.start()
        self.addCleanup(self.close_patch.stop)
        self.a = self.client(self.settings)
        self.register(self.a, "owner")
        self.b = self.client(self.settings)
        self.register(self.b, "outsider")
        self.wid = self.post(self.a, "/workspaces", {"name": "First newsroom"}).json()[
            "id"
        ]
        self.wid2 = self.post(
            self.a, "/workspaces", {"name": "Second newsroom"}
        ).json()["id"]
        self.db = self.a.app.state.db
        self.called = []

    def client(self, settings):
        c = TestClient(create_app(settings), base_url=settings.origin)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        return c

    def register(self, c, name):
        r = self.post(
            c,
            "/auth/register",
            {
                "email": name + "@example.invalid",
                "password": "fixture-only-password",
                "name": name,
                "accepted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)

    def post(self, c, path, json_body):
        return c.post("/api/v1" + path, headers=self.headers, json=json_body)

    def get(self, c, path):
        return c.get("/api/v1" + path)

    def upload(self, raw, mime, kind, *, wid=None, previous=None):
        data = {
            "workspace_id": wid or self.wid,
            "kind": kind,
            "rights_confirmed": "true",
        }
        if previous:
            data["previous"] = previous
        return self.a.post(
            "/api/v1/assets",
            headers=self.headers,
            data=data,
            files={"file": ("../../untrusted", raw, mime)},
        )

    def submit(self, operation, key="fixture-key-a", wid=None, client=None):
        return self.post(
            client or self.a,
            "/jobs/submit",
            {
                "workspace_id": wid or self.wid,
                "idempotency_key": key,
                "input": operation,
                "permits_provider_processing": True,
                "confirms_free_credits_and_no_billing": True,
            },
        )

    def translation(self, text="Fictional Jaipur bulletin"):
        return {
            "operation": "translation",
            "text": text,
            "source_language": "en-IN",
            "target_language": "hi-IN",
        }

    def tts(self, model="bulbul:v3", voice="shubh"):
        return {
            "operation": "speech_generation",
            "model": model,
            "voice": voice,
            "text": "काल्पनिक खबर",
            "language": "hi-IN",
            "sample_rate": 16000,
        }

    def getjob(self, jid, client=None):
        return self.get(client or self.a, "/jobs/" + jid)

    def execute(self, handler, settings=None, db=None):
        def guarded(request):
            self.assertEqual(request.url.host, "api.sarvam.ai")
            self.assertEqual(request.headers.get("api-subscription-key"), FIXTURE_KEY)
            self.called.append((request.method, request.url.path))
            return handler(request)

        return jobs.process_one(
            db or self.db,
            settings or self.settings,
            lambda s: SarvamAdapter(
                s, httpx.MockTransport(guarded), sleep=lambda _: None
            ),
        )

    def test_capabilities_secrets_and_isolation(self):
        caps = self.get(self.a, "/capabilities")
        self.assertEqual(caps.status_code, 200)
        self.assertTrue(caps.json()["live_enabled_for_account"])
        self.assertFalse(caps.json()["current_access_verified"])
        self.assertEqual(len(caps.json()["operations"]), 5)
        for secret in (FIXTURE_KEY, FIXTURE_MODEL, FIXTURE_VOICE):
            self.assertNotIn(secret, caps.text)
            self.assertNotIn(secret, repr(self.settings))
        self.assertFalse(
            self.get(self.b, "/capabilities").json()["live_enabled_for_account"]
        )
        self.assertEqual(self.get(self.b, "/workspaces/" + self.wid).status_code, 404)
        self.assertEqual(self.get(self.b, "/workspaces").json()["total"], 0)
        denied = self.submit(self.translation(), client=self.b)
        self.assertEqual(denied.status_code, 404)
        self.assertEqual(
            self.a.post("/api/v1/workspaces", json={"name": "blocked"}).status_code, 403
        )
        self.assertEqual(
            self.submit(self.tts("unconfigured", "secretish")).status_code, 400
        )

    def test_versioned_assets_and_restart(self):
        a = self.upload(tone(130), "audio/wav", "original_audio").json()
        b = self.upload(
            tone(140), "audio/wav", "original_audio", previous=a["id"]
        ).json()
        self.assertEqual(b["version"], 2)
        self.assertEqual(a["lineage"], b["lineage"])
        self.assertEqual(
            self.upload(
                tone(150), "audio/wav", "original_audio", previous=a["id"]
            ).status_code,
            409,
        )
        self.assertEqual(
            self.upload(
                tone(150),
                "audio/wav",
                "original_audio",
                wid=self.wid2,
                previous=b["id"],
            ).status_code,
            404,
        )
        self.assertEqual(self.get(self.b, "/assets/" + a["id"]).status_code, 404)
        self.assertEqual(
            self.get(self.b, "/assets/" + a["id"] + "/download").status_code, 404
        )
        self.assertEqual(
            self.get(
                self.a, "/assets/" + a["id"] + "?workspace_id=" + self.wid2
            ).status_code,
            404,
        )
        r = self.get(self.a, "/assets/" + a["id"] + "/download")
        self.assertEqual(r.content, tone(130))
        self.assertIn("attachment", r.headers["content-disposition"])
        self.assertNotIn("untrusted", r.headers["content-disposition"])
        self.assertEqual(
            self.upload(b"not wave", "audio/wav", "original_audio").status_code, 422
        )
        self.assertEqual(
            self.upload(
                b"%PDF-1.4 /JavaScript %%EOF", "application/pdf", "uploaded_document"
            ).status_code,
            422,
        )
        self.assertEqual(
            self.upload(b"<html></html>", "text/html", "uploaded_document").status_code,
            415,
        )
        c = self.client(self.settings)
        self.assertEqual(
            self.post(
                c,
                "/auth/login",
                {"email": "owner@example.invalid", "password": "fixture-only-password"},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.get(c, "/assets/" + b["id"] + "/download").content, tone(140)
        )
        with self.db.connect(write=True) as db:
            db.execute(
                "UPDATE shared_blobs SET bytes=? WHERE id=(SELECT blob FROM shared_assets WHERE id=?)",
                (b"tampered", a["id"]),
            )
        self.assertEqual(
            self.get(c, "/assets/" + a["id"] + "/download").status_code, 409
        )

    def test_idempotent_translation_verified_result_and_usage(self):
        resp = self.submit(self.translation())
        self.assertEqual(resp.status_code, 202, resp.text)
        jid = resp.json()["id"]
        self.assertEqual(self.submit(self.translation()).json()["id"], jid)
        self.assertEqual(self.submit(self.translation("changed")).status_code, 409)
        self.assertEqual(
            self.get(self.a, "/jobs?workspace_id=" + self.wid).json()["total"], 1
        )
        self.assertEqual(
            self.get(self.a, "/jobs?workspace_id=" + self.wid2).json()["total"], 0
        )
        self.assertEqual(self.getjob(jid, self.b).status_code, 404)
        self.assertEqual(
            self.post(
                self.b, "/jobs/" + jid + "/cancel", {"confirm": True}
            ).status_code,
            404,
        )
        restarted = Database(self.settings.database)

        def result(req):
            self.assertEqual(req.url.path, "/translate")
            self.assertEqual(json.loads(req.content)["source_language_code"], "en-IN")
            return httpx.Response(
                200,
                json={
                    "request_id": "fixture-receipt",
                    "translated_text": "काल्पनिक खबर",
                    "source_language_code": "en-IN",
                    "usage": {"input_characters": 23, "secret": "unsafe"},
                },
            )

        self.assertTrue(self.execute(result, db=restarted))
        self.assertFalse(self.execute(result, db=restarted))
        done = self.getjob(jid).json()
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["progress"], 100)
        self.assertEqual(done["attempts"], 1)
        self.assertEqual(done["receipt"]["provider_usage"], {"input_characters": 23})
        self.assertTrue(done["started"] and done["finished"])
        self.assertEqual(
            self.get(self.a, "/assets/" + done["output_ref"] + "/download").json()[
                "translated_text"
            ],
            "काल्पनिक खबर",
        )
        self.assertEqual(
            self.get(self.a, "/usage?workspace_id=" + self.wid).json()["summary"][0][
                "state"
            ],
            "completed",
        )
        self.assertEqual(self.submit(self.translation()).json()["id"], jid)
        self.assertEqual(len(self.called), 1)
        self.assertEqual(
            self.get(self.a, "/capabilities").json()["operations"]["translation"][
                "models"
            ]["sarvam-translate:v1"]["validated_successes"],
            1,
        )

    def test_tts_asr_reasoning_document_real_payload_contracts(self):
        wav = tone(190)
        # tone fixture uses 8 kHz; rebuild at the configured sample rate for a verified TTS result.
        import io
        import wave

        buf = io.BytesIO()
        with wave.open(buf, "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(16000)
            f.writeframes(b"\x01\x00" * 1600)
        wav = buf.getvalue()
        tts = self.submit(
            self.tts("configured-preview", "configured-voice"), "fixture-tts"
        ).json()

        def speech(req):
            data = json.loads(req.content)
            self.assertEqual(data["model"], FIXTURE_MODEL)
            self.assertEqual(data["speaker"], FIXTURE_VOICE)
            return httpx.Response(
                200, json={"audios": [base64.b64encode(wav).decode()]}
            )

        self.execute(speech)
        done = self.getjob(tts["id"]).json()
        self.assertEqual(done["status"], "completed", done)
        self.assertEqual(
            self.get(self.a, "/assets/" + done["output_ref"] + "/download").content, wav
        )
        self.assertNotIn(FIXTURE_MODEL, json.dumps(done))
        aid = done["output_ref"]
        asr = {"operation": "speech_recognition", "asset_id": aid, "language": "hi-IN"}
        self.assertEqual(
            self.submit(asr, "fixture-asr-other", wid=self.wid2).status_code, 404
        )
        r = self.submit(asr, "fixture-asr").json()

        def recognize(req):
            self.assertEqual(req.url.path, "/speech-to-text")
            self.assertIn(b"saaras:v4", req.content)
            return httpx.Response(200, json={"transcript": "काल्पनिक खबर"})

        self.execute(recognize)
        self.assertEqual(self.getjob(r["id"]).json()["status"], "completed")
        llm = self.submit(
            {
                "operation": "llm_reasoning",
                "language": "en-IN",
                "text": "Summarize this fictional headline.",
            },
            "fixture-llm",
        ).json()

        def reasoning(req):
            self.assertEqual(req.url.path, "/v2/chat/completions")
            payload = json.loads(req.content)
            self.assertEqual(payload["max_tokens"], 512)
            self.assertEqual(payload["reasoning_effort"], "none")
            self.assertFalse(payload["stream"])
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": "Fictional summary"},
                        }
                    ],
                    "usage": {"total_tokens": 42},
                },
            )

        self.execute(reasoning)
        self.assertEqual(self.getjob(llm["id"]).json()["status"], "completed")
        doc = self.upload(PDF, "application/pdf", "uploaded_document").json()
        d = self.submit(
            {
                "operation": "document_processing",
                "asset_id": doc["id"],
                "language": "en-IN",
            },
            "fixture-doc",
        ).json()

        def document(req):
            if req.method == "POST":
                self.assertEqual(req.url.path, "/doc-ai/v1/job/parse")
                self.assertEqual(req.headers["Idempotency-Key"], d["id"])
                return httpx.Response(
                    201, json={"job_id": "fixture-remote-doc", "status": "pending"}
                )
            if req.url.path.endswith("/status"):
                return httpx.Response(
                    200, json={"job_id": "fixture-remote-doc", "status": "completed"}
                )
            return httpx.Response(
                200,
                json={
                    "job_id": "fixture-remote-doc",
                    "type": "digitise",
                    "status": "completed",
                    "documents": [
                        {
                            "status": "completed",
                            "partial": False,
                            "page_count": 1,
                            "pages": [
                                {
                                    "page_num": 1,
                                    "status": "completed",
                                    "blocks": [
                                        {
                                            "text": "Fictional news",
                                            "layout_tag": "paragraph",
                                            "reading_order": 1,
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                    "usage": {"pages_succeeded": 1},
                },
            )

        self.execute(document)
        result = self.getjob(d["id"]).json()
        self.assertEqual(result["status"], "completed", result)
        self.assertTrue(result["remote_reference_recorded"])
        self.assertEqual(
            self.get(self.a, "/assets/" + result["output_ref"] + "/download").json()[
                "pages"
            ][0]["blocks"][0]["text"],
            "Fictional news",
        )
        self.assertEqual([r[0] for r in self.called[-3:]], ["POST", "GET", "GET"])

    def test_provider_errors_no_fake_success_or_retry(self):
        first = self.submit(self.translation(), "fixture-rate").json()
        self.execute(
            lambda _: httpx.Response(
                429,
                headers={"Retry-After": "20"},
                json={"error": {"message": FIXTURE_KEY}},
            )
        )
        r = self.getjob(first["id"]).json()
        self.assertEqual(
            (r["status"], r["error_code"], r["provider_status"], r["retry_after"]),
            ("failed", "rate_limited", 429, 20),
        )
        self.assertNotIn(FIXTURE_KEY, json.dumps(r))
        second = self.submit(self.translation(), "fixture-timeout").json()
        self.assertFalse(
            self.execute(lambda _: self.fail("Rate limited job dispatched too soon"))
        )
        with self.db.connect(write=True) as c:
            c.execute(
                "UPDATE shared_jobs SET finished='2000-01-01T00:00:00Z' WHERE id=?",
                (first["id"],),
            )

        def timeout(req):
            raise httpx.ReadTimeout("secret fixture", request=req)

        self.execute(timeout)
        r = self.getjob(second["id"]).json()
        self.assertTrue(r["outcome_unknown"])
        self.assertEqual(r["error_code"], "timeout")
        self.assertEqual(r["status"], "failed")
        self.assertEqual(
            self.submit(self.translation(), "fixture-timeout").json()["id"],
            second["id"],
        )
        self.assertFalse(self.execute(lambda _: self.fail("Retried unknown outcome")))
        third = self.submit(self.tts(), "fixture-invalid").json()
        self.execute(
            lambda _: httpx.Response(200, json={"audios": ["not-valid-base64"]})
        )
        r = self.getjob(third["id"]).json()
        self.assertEqual(r["status"], "failed")
        self.assertIsNone(r["output_ref"])
        self.assertTrue(r["outcome_unknown"])

    def test_cancel_and_interrupted_dispatch_fenced(self):
        queued = self.submit(self.translation(), "fixture-cancel").json()
        self.assertEqual(
            self.post(
                self.a, "/jobs/" + queued["id"] + "/cancel", {"confirm": True}
            ).json()["status"],
            "cancelled",
        )
        self.assertFalse(self.execute(lambda _: self.fail("Cancelled job dispatched")))
        active = self.submit(self.translation(), "fixture-active").json()
        j = jobs.claim(self.db, clock=100)
        jobs.mark_dispatch(self.db, j)
        self.assertEqual(
            self.post(
                self.a, "/jobs/" + active["id"] + "/cancel", {"confirm": True}
            ).json()["status"],
            "cancellation_requested",
        )
        self.assertIsNone(
            jobs.claim(Database(self.settings.database), clock=100 + jobs.LEASE + 1)
        )
        row = self.getjob(active["id"]).json()
        self.assertEqual(row["status"], "cancelled")
        self.assertTrue(row["outcome_unknown"])
        self.assertFalse(jobs.finish(self.db, j, error=None))
        # A different key cannot resend an uncertain identical request.
        self.assertEqual(
            self.submit(self.translation(), "fixture-restart-same").json()["id"],
            active["id"],
        )
        other = self.submit(
            self.translation("Different fictional bulletin"), "fixture-restart"
        ).json()
        j = jobs.claim(self.db, clock=100)
        jobs.mark_dispatch(self.db, j)
        jobs.claim(Database(self.settings.database), clock=100 + jobs.LEASE + 1)
        row = self.getjob(other["id"]).json()
        self.assertEqual(row["status"], "failed")
        self.assertTrue(row["outcome_unknown"])
        self.assertEqual(row["attempts"], 1)

    def test_different_browser_keys_collapse_pending_and_unknown_requests(self):
        operation = self.translation()
        first = self.submit(operation, "fixture-tab-a").json()
        duplicate = self.submit(operation, "fixture-tab-b").json()
        self.assertEqual(duplicate["id"], first["id"])
        self.assertEqual(
            self.submit(self.translation("Another text"), "fixture-tab-b").status_code,
            409,
        )
        self.execute(
            lambda _: httpx.Response(
                200,
                json={
                    "translated_text": "काल्पनिक खबर",
                    "source_language_code": "en-IN",
                },
            )
        )
        self.assertEqual(
            self.submit(operation, "fixture-tab-b").json()["id"], first["id"]
        )
        self.assertEqual(len(self.called), 1)
        next_job = self.submit(operation, "fixture-intentional").json()
        self.assertNotEqual(next_job["id"], first["id"])

        def timeout(req):
            raise httpx.ReadTimeout("fixture", request=req)

        self.execute(timeout)
        self.assertTrue(self.getjob(next_job["id"]).json()["replay_blocked"])
        self.assertEqual(
            self.submit(operation, "fixture-uncertain-tab").json()["id"], next_job["id"]
        )
        self.assertFalse(
            self.execute(lambda _: self.fail("Uncertain input was replayed"))
        )

    def test_paused_configuration_retains_queue_and_changed_key_fails_before_dispatch(
        self,
    ):
        original = self.submit(self.translation(), "fixture-paused").json()
        paused = replace(self.settings, foundation_enabled=False)
        self.assertFalse(
            jobs.process_one(
                self.db, paused, lambda _: self.fail("Disabled worker dispatched")
            )
        )
        self.assertEqual(self.getjob(original["id"]).json()["status"], "queued")
        changed = replace(self.settings, provider_key="other-fixture-key")
        self.assertTrue(
            jobs.process_one(
                self.db, changed, lambda _: self.fail("Changed key dispatched")
            )
        )
        result = self.getjob(original["id"]).json()
        self.assertEqual(result["error_code"], "provider_configuration_changed")
        self.assertFalse(result["outcome_unknown"])
        self.assertEqual(result["status"], "failed")

    def test_validated_result_storage_failure_keeps_usage_and_blocks_replay(self):
        job = self.submit(self.translation(), "fixture-result-storage").json()
        with patch("shruti_backend.foundation.assets.MAX_WORKSPACE_BYTES", 1):
            self.execute(
                lambda _: httpx.Response(
                    200,
                    json={
                        "translated_text": "काल्पनिक खबर",
                        "source_language_code": "en-IN",
                        "request_id": "fixture-receipt",
                        "usage": {"input_characters": 23},
                    },
                )
            )
        result = self.getjob(job["id"]).json()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error_code"], "provider_output_storage_failed")
        self.assertEqual(result["receipt"]["provider_usage"], {"input_characters": 23})
        self.assertIsNone(result["output_ref"])
        self.assertFalse(result["outcome_unknown"])
        self.assertTrue(result["replay_blocked"])
        self.assertEqual(
            self.get(self.a, "/usage").json()["summary"][0]["state"], "completed"
        )
        self.assertEqual(
            self.submit(self.translation(), "fixture-storage-retry").json()["id"],
            job["id"],
        )

    def test_pinned_fingerprint_detects_mutated_provider_input(self):
        job = self.submit(self.translation(), "fixture-tamper").json()
        with self.db.connect(write=True) as c:
            from shruti_backend.db import digest, dumps

            row = c.execute(
                "SELECT a.blob,b.bytes FROM shared_assets a JOIN shared_blobs b ON b.id=a.blob WHERE a.id=?",
                (job["input_ref"],),
            ).fetchone()
            data = json.loads(row["bytes"])
            self.assertNotIn("provider_config_digest", data)
            self.assertNotIn("configuration_digest", data)
            data["text"] = "Changed without authorization."
            raw = dumps(data).encode()
            c.execute("UPDATE shared_blobs SET bytes=? WHERE id=?", (raw, row["blob"]))
            c.execute(
                "UPDATE shared_assets SET checksum=?,size=? WHERE id=?",
                (digest(raw), len(raw), job["input_ref"]),
            )
        self.assertTrue(
            jobs.process_one(
                self.db, self.settings, lambda _: self.fail("Changed input dispatched")
            )
        )
        self.assertEqual(
            self.getjob(job["id"]).json()["error_code"], "input_fingerprint_mismatch"
        )

    def test_v8_idempotency_keys_are_preserved_on_migration(self):
        job = self.submit(self.translation(), "fixture-v8-key").json()
        with self.db.connect(write=True) as c:
            c.execute("DROP TABLE shared_job_keys")
            c.execute("DROP TABLE shared_job_configs")
            c.execute("PRAGMA user_version=8")
        migrated = Database(self.settings.database)
        with migrated.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 16)
            self.assertEqual(
                c.execute(
                    "SELECT job FROM shared_job_keys WHERE idempotency_key='fixture-v8-key'"
                ).fetchone()[0],
                job["id"],
            )
        self.assertEqual(
            self.submit(self.translation(), "fixture-v8-key").json()["id"], job["id"]
        )

    def test_unpinned_old_queued_job_cannot_dispatch(self):
        job = self.submit(self.translation(), "fixture-old-unpinned").json()
        with self.db.connect(write=True) as c:
            c.execute("DELETE FROM shared_job_configs WHERE job=?", (job["id"],))
        self.assertTrue(
            jobs.process_one(
                self.db,
                self.settings,
                lambda _: self.fail("Old unpinned input dispatched"),
            )
        )
        result = self.getjob(job["id"]).json()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["error_code"], "provider_configuration_changed")
        self.assertFalse(result["outcome_unknown"])

    def test_budget_and_disabled_gate(self):
        settings = replace(self.settings, foundation_free_credits=False)
        c = self.client(settings)
        self.assertEqual(
            self.post(
                c,
                "/auth/login",
                {"email": "owner@example.invalid", "password": "fixture-only-password"},
            ).status_code,
            200,
        )
        self.assertEqual(self.submit(self.translation(), client=c).status_code, 503)
        enabled = self.submit(self.translation(), "fixture-budget").json()
        self.execute(
            lambda _: httpx.Response(402, json={"error": {"message": "no credits"}})
        )
        row = self.getjob(enabled["id"]).json()
        self.assertEqual(row["provider_status"], 402)
        # No refund merely because the provider returned a failure.
        low = self.client(replace(self.settings, foundation_call_cap=1))
        self.assertEqual(
            self.post(
                low,
                "/auth/login",
                {"email": "owner@example.invalid", "password": "fixture-only-password"},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.submit(
                self.translation(), "fixture-over-budget", client=low
            ).status_code,
            429,
        )

    def test_legacy_audio_import_is_private_and_integrity_checked(self):
        sample = self.a.post(
            "/api/v1/anatomy/inspect",
            headers=self.headers,
            files={"file": ("synthetic.wav", tone(120), "audio/wav")},
            data={"rights_confirmed": "true", "language": "hi-IN"},
        )
        self.assertEqual(sample.status_code, 200, sample.text)
        body = {
            "workspace_id": self.wid,
            "audio_id": sample.json()["id"],
            "rights_confirmed": True,
        }
        result = self.post(self.a, "/assets/import-audio", body)
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(result.json()["origin"], "legacy_audio_import")
        self.assertEqual(
            self.post(self.a, "/assets/import-audio", body).json()["id"],
            result.json()["id"],
        )
        self.assertEqual(
            self.post(self.b, "/assets/import-audio", body).status_code, 404
        )

    def test_document_partial_and_llm_truncated_are_failed(self):
        llm = self.submit(
            {
                "operation": "llm_reasoning",
                "language": "en-IN",
                "text": "Fictional input",
            },
            "fixture-truncated",
        ).json()
        self.execute(
            lambda _: httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "length",
                            "message": {"content": "Incomplete"},
                        }
                    ]
                },
            )
        )
        self.assertEqual(self.getjob(llm["id"]).json()["status"], "failed")
        self.assertIsNone(self.getjob(llm["id"]).json()["output_ref"])
        doc = self.upload(PDF, "application/pdf", "uploaded_document").json()
        job = self.submit(
            {
                "operation": "document_processing",
                "asset_id": doc["id"],
                "language": "en-IN",
            },
            "fixture-partial",
        ).json()

        def partial(req):
            return (
                httpx.Response(201, json={"job_id": "remote-1", "status": "pending"})
                if req.method == "POST"
                else httpx.Response(
                    200, json={"job_id": "remote-1", "status": "partially_completed"}
                )
            )

        self.execute(partial)
        self.assertEqual(
            self.getjob(job["id"]).json()["error_code"], "document_partially_completed"
        )
        self.assertIsNone(self.getjob(job["id"]).json()["output_ref"])

    def test_job_pins_original_asset_even_after_new_version(self):
        original = tone(120)
        old = self.upload(original, "audio/wav", "original_audio").json()
        queued = self.submit(
            {
                "operation": "speech_recognition",
                "asset_id": old["id"],
                "language": "hi-IN",
            },
            "fixture-pinned",
        ).json()
        latest = self.upload(
            tone(220), "audio/wav", "original_audio", previous=old["id"]
        ).json()
        self.assertEqual(latest["version"], 2)

        def asr(req):
            self.assertIn(original, req.content)
            self.assertNotIn(tone(220), req.content)
            return httpx.Response(200, json={"transcript": "Fixture historical result"})

        self.execute(asr)
        result = self.getjob(queued["id"]).json()
        self.assertEqual(result["status"], "completed")
        request_asset = self.get(
            self.a, "/assets/" + result["input_ref"] + "/download"
        ).json()
        self.assertEqual(request_asset["asset_id"], old["id"])
        self.assertEqual(request_asset["input_asset_sha256"], old["checksum"])
        self.assertEqual(
            self.submit(
                self.translation(FIXTURE_KEY), "fixture-reject-secret"
            ).status_code,
            422,
        )

    def test_actual_v6_database_migrates_additively(self):
        import sqlite3
        from contextlib import closing

        from shruti_backend.db import SCHEMA
        from shruti_backend.newsroom.schema import NEWSROOM_SCHEMA

        path = self.settings.database.with_name("v6-original.sqlite3")
        with closing(sqlite3.connect(path)) as conn:
            conn.executescript(SCHEMA + NEWSROOM_SCHEMA)
            conn.execute(
                "INSERT INTO users(id,email,name) VALUES('original','original@example.invalid','Original')"
            )
            conn.execute("PRAGMA user_version=6")
            conn.commit()
        migrated = Database(path)
        with migrated.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 16)
            self.assertEqual(
                c.execute("SELECT email FROM users WHERE id='original'").fetchone()[0],
                "original@example.invalid",
            )
            self.assertEqual(
                c.execute("SELECT count(*) FROM shared_jobs").fetchone()[0], 0
            )

    def test_v6_migration_and_worker_actual_lifecycle(self):
        with self.db.connect(write=True) as c:
            c.execute("PRAGMA user_version=6")
        migrated = Database(self.settings.database)
        with migrated.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 16)
            self.assertEqual(
                c.execute("SELECT count(*) FROM shared_workspaces").fetchone()[0], 2
            )
        queued = self.submit(self.translation(), "fixture-worker").json()
        worker = jobs.Worker(
            migrated,
            self.settings,
            lambda s: SarvamAdapter(
                s,
                httpx.MockTransport(
                    lambda _: httpx.Response(
                        200,
                        json={
                            "translated_text": "काल्पनिक",
                            "source_language_code": "en-IN",
                        },
                    )
                ),
            ),
        )
        worker.thread.start()
        try:
            for _ in range(50):
                if self.getjob(queued["id"]).json()["status"] == "completed":
                    break
                time.sleep(0.05)
            self.assertEqual(self.getjob(queued["id"]).json()["status"], "completed")
        finally:
            worker.stop.set()
            worker.thread.join(timeout=5)
        self.assertFalse(worker.thread.is_alive())


if __name__ == "__main__":
    unittest.main()
