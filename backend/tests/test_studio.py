"""Voice Studio regression tests. HTTP transport and audio are isolated fixtures."""

import base64
import io
import json
import tempfile
import unittest
import wave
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
from shruti_backend.studio.materialize import reconcile_one


def fixture_wav():
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(b"\x01\x00" * 16000)
    return f.getvalue()


class StudioTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(d.name) / "studio.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            smtp_host="",
            smtp_user="",
            smtp_password="",
            smtp_from="",
            live_enabled=True,
            live_owner="local:studio@example.invalid",
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=20,
            provider_key="fixture-studio-key",
            preview_model="fixture-preview-model",
            preview_voice="fixture-first-speaker",
            preview_voice_two="fixture-second-speaker",
        )
        for name in ("start", "close"):
            p = patch("shruti_backend.main.SharedWorker." + name)
            p.start()
            self.addCleanup(p.stop)
        self.a = self.client("studio")
        self.b = self.client("other")
        self.db = self.a.app.state.db
        self.wid = self.post("/workspaces", {"name": "Voice desk"}).json()["id"]
        self.calls = []

    def client(self, name):
        c = TestClient(create_app(self.settings), base_url=self.settings.origin)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        r = c.post(
            "/api/v1/auth/register",
            headers=self.headers,
            json={
                "email": name + "@example.invalid",
                "password": "test-password-fixture",
                "name": name,
                "accepted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        return c

    @property
    def headers(self):
        return {"Origin": self.settings.origin, "X-Shruti-Request": "1"}

    def post(self, path, body, client=None):
        return (client or self.a).post(
            "/api/v1" + path, headers=self.headers, json=body
        )

    def get(self, path, client=None):
        return (client or self.a).get("/api/v1" + path)

    def draft(self, model="bulbul:v3", voice="shubh"):
        return {
            "title": "Original user script",
            "model": model,
            "sample_rate": 16000,
            "segments": [
                {
                    "text": "A regional bulletin.",
                    "language": "en-IN" if model == "bulbul:v3" else "hi-IN",
                    "voice": voice,
                },
                {"text": "A second paragraph.", "language": "hi-IN", "voice": voice},
            ],
            "glossary": [{"term": "bulletin", "spoken": "news bulletin"}],
        }

    def script(self, draft=None):
        r = self.post(
            "/studio/scripts", {"workspace_id": self.wid, **(draft or self.draft())}
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def generation_body(self, script, key="fixture-idempotency-key", **extra):
        return {
            "script_id": script["id"],
            "version": script["revision"]["version"],
            "idempotency_key": key,
            "permits_provider_processing": True,
            "confirms_free_credits_and_no_billing": True,
            **extra,
        }

    def execute(self, fail_at=None, db=None):
        def handler(request):
            self.assertEqual(request.url.host, "api.sarvam.ai")
            self.assertEqual(request.url.path, "/text-to-speech")
            self.assertEqual(
                request.headers.get("api-subscription-key"), self.settings.provider_key
            )
            body = json.loads(request.content)
            self.calls.append(body)
            if fail_at == len(self.calls):
                return httpx.Response(400, json={"message": "fixture error"})
            return httpx.Response(
                200,
                json={
                    "audios": [base64.b64encode(fixture_wav()).decode()],
                    "request_id": "fixture-tts",
                },
            )

        return jobs.process_one(
            db or self.db,
            self.settings,
            lambda x: SarvamAdapter(
                x, httpx.MockTransport(handler), sleep=lambda _: None
            ),
        )

    def reconcile(self, db=None):
        for _ in range(100):
            if not reconcile_one(db or self.db, self.settings):
                return
        self.fail("reconcile did not converge")

    def test_draft_versions_and_isolation(self):
        s = self.script()
        self.assertEqual(
            self.get("/studio/scripts/" + s["id"], self.b).status_code, 404
        )
        self.assertEqual(self.get("/studio/scripts", self.b).json()["items"], [])
        url = "/api/v1/studio/scripts/" + s["id"]
        draft = self.draft()
        draft["segments"][0]["text"] = "Changed paragraph."
        change = self.a.patch(
            url, headers=self.headers, json={**draft, "expected_version": 1}
        )
        self.assertEqual(change.status_code, 200, change.text)
        self.assertEqual(change.json()["current_version"], 2)
        self.assertEqual(
            self.get("/studio/scripts/" + s["id"] + "?version=1").json()["revision"][
                "segments"
            ][0]["text"],
            "A regional bulletin.",
        )
        self.assertEqual(
            self.a.patch(
                url, headers=self.headers, json={**draft, "expected_version": 1}
            ).status_code,
            409,
        )
        self.assertEqual(
            self.a.patch(
                url, headers=self.headers, json={**draft, "expected_version": 2}
            ).json()["current_version"],
            2,
        )
        self.assertEqual(
            self.get("/studio/scripts/" + s["id"], self.b).status_code, 404
        )
        self.assertEqual(self.calls, [])

    def test_multiple_voices_and_real_pipeline_contract(self):
        s = self.script()
        body = self.generation_body(s, voices=["shubh", "ritu"])
        estimate = self.post("/studio/plan", {"script_id": s["id"], "version": 1})
        self.assertEqual(estimate.status_code, 200, estimate.text)
        self.assertEqual(
            estimate.json()["parts"][0]["input"]["text"], "A regional news bulletin."
        )
        r = self.post("/studio/generate-batch", body)
        self.assertEqual(r.status_code, 202, r.text)
        rows = r.json()["items"]
        duplicate = self.post("/studio/generate-batch", body)
        self.assertEqual(
            [x["id"] for x in duplicate.json()["items"]], [x["id"] for x in rows]
        )
        self.assertEqual(
            self.get("/studio/generations/" + rows[0]["id"], self.b).status_code, 404
        )
        reopened = Database(self.settings.database)
        for _ in range(4):
            self.assertTrue(self.execute(db=reopened))
        self.assertFalse(self.execute(db=reopened))
        self.reconcile(reopened)
        self.assertEqual({x["speaker"] for x in self.calls}, {"shubh", "ritu"})
        for g in rows:
            result = self.get("/studio/generations/" + g["id"]).json()
            self.assertEqual(result["status"], "completed", result)
            self.assertEqual(result["completed_parts"], 2)
            aid = result["assembled_asset"]
            self.assertTrue(aid)
            download = self.get("/audio/" + aid + "/download")
            self.assertEqual(download.status_code, 200)
            self.assertTrue(download.content.startswith(b"RIFF"))
            self.assertEqual(
                self.get("/audio/" + aid + "/download", self.b).status_code, 404
            )
            self.assertGreater(
                len(self.get("/audio/" + aid + "/waveform").json()["peaks"]), 0
            )
        # Local materialization is idempotent, no provider dispatch.
        self.reconcile()
        self.assertEqual(len(self.calls), 4)

    def test_partial_failure_regeneration_preserves_other_paragraph(self):
        s = self.script()
        r = self.post("/studio/generate", self.generation_body(s))
        self.assertEqual(r.status_code, 202, r.text)
        gid = r.json()["id"]
        self.execute(fail_at=2)
        self.execute(fail_at=2)
        self.reconcile()
        g = self.get("/studio/generations/" + gid).json()
        self.assertEqual(g["status"], "partial_failure")
        ok = next(p for p in g["parts"] if p["audio_asset"])
        failed = next(p for p in g["parts"] if p["job"]["status"] == "failed")
        r = self.post(
            "/studio/regenerate-segment",
            {
                "generation_id": gid,
                "positions": [failed["position"]],
                "idempotency_key": "regenerate-failed-1",
                "permits_provider_processing": True,
                "confirms_free_credits_and_no_billing": True,
            },
        )
        self.assertEqual(r.status_code, 202, r.text)
        new = r.json()
        self.assertEqual(new["parts"][ok["ordinal"]]["audio_asset"], ok["audio_asset"])
        self.assertTrue(self.execute())
        self.reconcile()
        self.assertEqual(
            self.get("/studio/generations/" + new["id"]).json()["status"], "completed"
        )
        self.assertEqual(
            self.get("/studio/generations/" + gid).json()["status"], "partial_failure"
        )
        self.assertEqual(len(self.calls), 3)

    def test_long_script_and_atomic_budget(self):
        draft = self.draft()
        draft["segments"] = [
            {
                "text": " ".join(f"word{i:04d}" for i in range(680)),
                "language": "en-IN",
                "voice": "shubh",
            }
        ]
        s = self.script(draft)
        body = self.generation_body(s)
        p = self.post("/studio/plan", {"script_id": s["id"], "version": 1}).json()
        self.assertEqual(p["requests"], 3)
        self.assertTrue(all(len(x["input"]["text"]) <= 2500 for x in p["parts"]))
        self.assertEqual(
            " ".join(x["input"]["text"] for x in p["parts"]),
            draft["segments"][0]["text"].strip(),
        )
        with patch.object(
            self.a.app.state, "settings", replace(self.settings, foundation_call_cap=2)
        ):
            r = self.post("/studio/generate", body)
            self.assertEqual(r.status_code, 429, r.text)
        with self.db.connect() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM studio_generations").fetchone()[0], 0
            )
            self.assertEqual(
                c.execute("SELECT count(*) FROM shared_jobs").fetchone()[0], 0
            )

    def test_preview_alias_and_disabled_guard(self):
        caps = self.get("/studio/models")
        self.assertNotIn(self.settings.preview_voice_two, caps.text)
        self.assertNotIn(self.settings.preview_model, caps.text)
        self.assertEqual(
            caps.json()["models"]["configured-preview"]["voices"],
            ["configured-voice", "configured-voice-2"],
        )
        s = self.script(self.draft("configured-preview", "configured-voice"))
        body = self.generation_body(
            s, positions=[0], voice_override="configured-voice-2"
        )
        with patch.object(
            self.a.app.state,
            "settings",
            replace(self.settings, foundation_free_credits=False),
        ):
            self.assertEqual(self.post("/studio/generate", body).status_code, 503)
        self.assertEqual(self.post("/studio/generate", body).status_code, 202)
        self.execute()
        self.assertEqual(self.calls[-1]["speaker"], self.settings.preview_voice_two)
        self.assertEqual(self.calls[-1]["model"], self.settings.preview_model)

    def test_local_storage_retry_does_not_dispatch_again(self):
        s = self.script()
        g = self.post("/studio/generate", self.generation_body(s, positions=[0])).json()
        self.execute()
        from fastapi import HTTPException

        with patch(
            "shruti_backend.studio.materialize.import_recording",
            side_effect=HTTPException(409, "fixture storage limit"),
        ):
            self.reconcile()
        failed = self.get("/studio/generations/" + g["id"]).json()
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["parts"][0]["job"]["status"], "completed")
        self.assertTrue(failed["parts"][0]["storage_error"])
        self.assertEqual(
            self.post(
                "/studio/generations/" + g["id"] + "/retry-storage", {}
            ).status_code,
            200,
        )
        self.reconcile()
        self.assertEqual(
            self.get("/studio/generations/" + g["id"]).json()["status"], "completed"
        )
        self.assertEqual(len(self.calls), 1)

    def test_corrupted_manifest_cannot_produce_recording(self):
        s = self.script()
        g = self.post("/studio/generate", self.generation_body(s, positions=[0])).json()
        self.execute()
        with self.db.connect(write=True) as c:
            c.execute(
                "UPDATE studio_generation_segments SET input='{}' WHERE generation=?",
                (g["id"],),
            )
        self.reconcile()
        self.assertEqual(self.get("/studio/generations/" + g["id"]).status_code, 409)
        with self.db.connect() as c:
            self.assertIsNone(
                c.execute(
                    "SELECT assembled_asset FROM studio_generations WHERE id=?",
                    (g["id"],),
                ).fetchone()[0]
            )
            self.assertEqual(
                c.execute("SELECT count(*) FROM library_audio").fetchone()[0], 0
            )
        self.assertEqual(len(self.calls), 1)

    def test_tagged_preview_limit_and_workspace_migration(self):
        d = self.draft("configured-preview", "configured-voice")
        d["segments"][0]["text"] = "<happy>" + "speech " * 80
        s = self.script(d)
        r = self.post("/studio/plan", {"script_id": s["id"], "version": 1})
        self.assertEqual(r.status_code, 422, r.text)
        with self.db.connect(write=True) as c:
            c.execute("PRAGMA user_version=9")
        reopened = Database(self.settings.database)
        with reopened.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 10)
            self.assertEqual(
                c.execute("SELECT count(*) FROM studio_scripts").fetchone()[0], 1
            )
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_unauthorized_bad_settings_never_reserve(self):
        d = self.draft("configured-preview", "configured-voice")
        d["segments"][0]["language"] = "en-IN"
        self.assertEqual(
            self.post("/studio/scripts", {"workspace_id": self.wid, **d}).status_code,
            422,
        )
        s = self.script()
        r = self.post("/studio/generate", self.generation_body(s), self.b)
        self.assertEqual(r.status_code, 404)
        with self.db.connect() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM shared_usage").fetchone()[0], 0
            )


if __name__ == "__main__":
    unittest.main()
