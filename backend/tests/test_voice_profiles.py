"""Private reference profiles with disposable test-only PCM fixtures."""

import io
import math
import struct
import tempfile
import unittest
import wave
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from shruti_backend.config import Settings
from shruti_backend.main import create_app
from shruti_backend.voice_profiles.service import comparison_profile


def pcm(freq, seconds=1):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(
            b"".join(
                struct.pack(
                    "<h", round(6000 * math.sin(i * 2 * math.pi * freq / 16000))
                )
                for i in range(int(16000 * seconds))
            )
        )
    return f.getvalue()


class VoiceProfilesTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(t.name) / "profiles.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            smtp_host="",
            smtp_password="",
            smtp_user="",
            smtp_from="",
            foundation_enabled=False,
            live_enabled=False,
            provider_key="",
            audio_max_seconds=60,
            audio_storage_mib=64,
        )
        for n in ("start", "close"):
            p = patch("shruti_backend.main.SharedWorker." + n)
            p.start()
            self.addCleanup(p.stop)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.a = self.client("owner")
        self.b = self.client("other")
        self.wid = self.ok(self.post("/workspaces", {"name": "Reference test"}))["id"]

    def client(self, name):
        c = TestClient(create_app(self.settings), base_url=self.settings.origin)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        self.assertEqual(
            c.post(
                "/api/v1/auth/register",
                headers=self.headers,
                json={
                    "email": name + "@example.invalid",
                    "password": "fixture-only-password",
                    "name": name,
                    "accepted": True,
                },
            ).status_code,
            200,
        )
        return c

    def post(self, path, body, client=None):
        return (client or self.a).post(
            "/api/v1" + path, headers=self.headers, json=body
        )

    def get(self, path, client=None):
        return (client or self.a).get("/api/v1" + path)

    def ok(self, r):
        self.assertIn(r.status_code, (200, 201), r.text)
        return r.json()

    def upload(self, freq, source="human_reference"):
        return self.ok(
            self.a.post(
                "/api/v1/audio/upload",
                headers=self.headers,
                data={
                    "workspace_id": self.wid,
                    "rights_confirmed": "true",
                    "declared_source": source,
                },
                files={"file": ("fixture.wav", pcm(freq), "audio/wav")},
            )
        )["items"][0]

    def profile(self):
        return self.ok(
            self.post(
                "/profiles/reference",
                {
                    "name": "Private fixture profile",
                    "language": "hi-IN",
                    "speaker_description": "Authorized testing fixture",
                    "purpose": "Test coverage",
                },
            )
        )

    def reference(self, aid):
        return {
            "asset_id": aid,
            "language": "hi-IN",
            "consent_documentation": "Fixture only, authorization test",
            "recording_purpose": "Test coverage",
            "confirms_speaker_consent": True,
        }

    def test_versioned_analysis_and_revoke(self):
        profile = self.profile()
        pid = profile["id"]
        self.assertEqual(self.get("/profiles/" + pid, self.b).status_code, 404)
        self.assertEqual(
            self.post("/profiles/" + pid + "/analyze", {}).status_code, 422
        )
        a, b = self.upload(180), self.upload(240)
        detail = self.ok(
            self.post("/profiles/" + pid + "/references", self.reference(a["id"]))
        )
        self.assertEqual(detail["version"], 2)
        ref = detail["references"][0]["id"]
        self.assertEqual(
            self.post(
                "/profiles/" + pid + "/references", self.reference(a["id"])
            ).status_code,
            409,
        )
        detail = self.ok(
            self.post("/profiles/" + pid + "/references", self.reference(b["id"]))
        )
        self.assertEqual(detail["version"], 3)
        report = self.ok(self.post("/profiles/" + pid + "/analyze", {}))
        self.assertEqual(report["reference_recordings"], 2)
        self.assertEqual(report["speaking_rate_coverage"], 0)
        self.assertEqual(
            report["recording_distributions"]["pitch_median_hz"]["count"], 2
        )
        self.assertGreater(
            report["recording_distributions"]["pitch_median_hz"]["p90"],
            report["recording_distributions"]["pitch_median_hz"]["p10"],
        )
        with self.a.app.state.db.connect() as c:
            uid = c.execute(
                "SELECT owner FROM voice_reference_profiles WHERE id=?", (pid,)
            ).fetchone()[0]
            self.assertEqual(len(comparison_profile(c, uid, pid)["items"]), 2)
        detail = self.ok(
            self.post(
                "/profiles/" + pid + "/references/" + ref + "/revoke",
                {"reason": "Consent withdrawn"},
            )
        )
        self.assertEqual(detail["version"], 4)
        self.assertEqual(len(detail["references"]), 1)
        self.assertTrue(detail["analyses"][0]["stale"])
        self.assertEqual(len(detail["versions"]), 4)
        historical = self.ok(self.get("/profiles/" + pid + "/versions/3"))
        self.assertEqual(historical["reference_count"], 2)
        comparison_asset = self.upload(310, "uploaded")
        self.assertEqual(
            self.post(
                "/profiles/" + pid + "/compare",
                {"asset_id": comparison_asset["id"], "reference_ids": [ref]},
            ).status_code,
            422,
        )
        comparison = self.ok(
            self.post(
                "/profiles/" + pid + "/compare",
                {
                    "asset_id": comparison_asset["id"],
                    "reference_ids": [detail["references"][0]["id"]],
                },
            )
        )
        self.assertEqual(len(comparison["report"]["inputs"]), 2)
        self.assertEqual(
            self.get("/comparison/" + comparison["report"]["id"], self.b).status_code,
            404,
        )

    def test_consent_presets_and_archive(self):
        p = self.profile()
        path = "/profiles/" + p["id"]
        a = self.upload(180, "uploaded")
        self.assertEqual(
            self.post(path + "/references", self.reference(a["id"])).status_code, 422
        )
        a = self.upload(200)
        no_consent = self.reference(a["id"])
        no_consent["confirms_speaker_consent"] = False
        self.assertEqual(self.post(path + "/references", no_consent).status_code, 422)
        self.ok(self.post(path + "/references", self.reference(a["id"])))
        models = self.ok(self.get("/profiles/reference/models"))["models"]
        name, spec = next(iter(models.items()))
        language = spec["languages"][0]
        voice = next(
            v
            for v in spec["voices"]
            if not spec.get("voice_languages") or spec["voice_languages"][v] == language
        )
        preset = {
            "name": "Bulletins",
            "style": "News bulletin",
            "model": name,
            "language": language,
            "voice": voice,
            "sample_rate": spec["sample_rates"][0],
        }
        self.assertEqual(
            self.post(
                path + "/presets", {**preset, "voice": "non-existent"}
            ).status_code,
            422,
        )
        saved = self.ok(self.post(path + "/presets", preset))
        self.assertEqual(
            self.ok(self.get(path + "/presets/" + saved["id"]))["voice"], voice
        )
        b = self.upload(240)
        self.ok(self.post(path + "/references", self.reference(b["id"])))
        self.assertEqual(self.get(path + "/presets/" + saved["id"]).status_code, 409)
        self.ok(self.a.delete("/api/v1" + path, headers=self.headers))
        self.assertEqual(self.get(path).status_code, 404)
        self.assertEqual(self.ok(self.get("/profiles/reference"))["items"], [])
