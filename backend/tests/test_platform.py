"""API integration tests using artificial calibration signals, no external calls."""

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
from shruti_backend.foundation.schema import SCHEMA_VERSION
from shruti_backend.main import create_app


def tone(hz):
    file = io.BytesIO()
    with wave.open(file, "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        w.writeframes(
            b"".join(
                struct.pack("<h", round(8000 * math.sin(2 * math.pi * hz * i / 8000)))
                for i in range(8000)
            )
        )
    return file.getvalue()


class PlatformTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(self.tmp.name) / "private.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            live_enabled=False,
        )
        self.app = create_app(self.settings)
        self.client = TestClient(self.app, base_url=self.settings.origin)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}

    def post(self, path, **kwargs):
        return self.client.post("/api/v1" + path, headers=self.headers, **kwargs)

    def register(self, email="a@example.invalid"):
        r = self.post(
            "/auth/register",
            json={
                "name": "Fixture User",
                "email": email,
                "password": "not-a-real-password",
                "accepted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)

    def upload(self, freq, dataset=None, rights=True):
        form = {"rights_confirmed": str(rights).lower(), "language": "und"}
        if dataset:
            form["dataset_id"] = dataset
        return self.post(
            "/anatomy/inspect",
            files={"file": ("signal.wav", tone(freq), "audio/wav")},
            data=form,
        )

    def test_authentication_and_boundaries(self):
        health = self.client.get("/api/v1/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["version"], str(SCHEMA_VERSION))
        self.assertEqual(self.client.get("/api/v1/workspace").status_code, 401)
        self.assertEqual(
            self.client.post("/api/v1/auth/register", json={}).status_code, 403
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/auth/register",
                headers={"Origin": "https://bad.invalid", "X-Shruti-Request": "1"},
                json={},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/api/v1/health", headers={"Host": "bad.invalid"}
            ).status_code,
            400,
        )
        self.register()
        r = self.client.get("/api/v1/auth/session")
        self.assertEqual(r.json()["user"]["email"], "a@example.invalid")
        r = self.post("/auth/logout", json={})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/workspace").status_code, 401)
        self.assertEqual(
            self.post(
                "/auth/login", json={"email": "a@example.invalid", "password": "wrong"}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.post(
                "/auth/login",
                json={"email": "a@example.invalid", "password": "not-a-real-password"},
            ).status_code,
            200,
        )

    def test_full_data_path(self):
        self.register()
        did = self.post(
            "/datasets",
            json={"name": "Calibration", "language": "und", "license": "Private"},
        ).json()[0]["id"]
        self.assertEqual(self.upload(180, did, False).status_code, 400)
        r = self.upload(180, did)
        self.assertEqual(r.status_code, 200, r.text)
        a = r.json()
        r = self.upload(240, did)
        self.assertEqual(r.status_code, 200, r.text)
        b = r.json()
        self.assertGreater(a["metrics"]["pitchMeanHz"], 170)
        self.assertLess(a["metrics"]["pitchMeanHz"], 190)
        self.assertIsNone(a["metrics"]["speakingRateSps"])
        self.assertEqual(a["signalModel"]["model_id"], "shruti-signal-v1")
        self.assertEqual(self.upload(180, did).status_code, 400)
        self.assertEqual(
            self.client.get("/api/v1/anatomy/samples/" + a["id"] + "/wav").content,
            tone(180),
        )
        self.assertEqual(self.client.get("/api/v1/datasets").json()[0]["samples"], 2)
        self.assertEqual(
            self.post(
                "/profiles",
                json={"name": "Signal reference", "sample_ids": [a["id"], b["id"]]},
            ).status_code,
            200,
        )
        r = self.post("/comparison", json={"left_id": a["id"], "right_id": b["id"]})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.post("/stress", json={"sample_ids": [a["id"], b["id"]]})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.post("/benchmarks/run", json={})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.post(
            "/benchmarks/screen",
            json={
                "case_id": "ISR-01",
                "transcript": "आपकी किस्त एक लाख पाँच हजार रुपये है।",
                "fictional": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["screen"]["status"], "automated_pass")
        r = self.post(
            "/tts/generate", json={"baseline": "एक सौ रुपये", "variant": "₹100"}
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(
            self.post(
                "/tts/execute",
                json={
                    "experiment_id": r.json()["id"],
                    "exact_checksum": r.json()["checksum"],
                    "independent_reviewer": "Independent",
                    "independent_review_confirmed": True,
                    "free_credit_confirmed": True,
                    "fictional_only": True,
                },
            ).status_code,
            403,
        )
        self.assertEqual(len(self.client.get("/api/v1/reports").json()["analyses"]), 2)
        # Another account cannot access any resource even with its ID.
        self.post("/auth/logout", json={})
        self.register("b@example.invalid")
        ws = self.client.get("/api/v1/workspace").json()
        self.assertFalse(
            ws["datasets"] or ws["samples"] or ws["profiles"] or ws["experiments"]
        )
        self.assertEqual(
            self.client.get("/api/v1/anatomy/samples/" + a["id"]).status_code, 404
        )
        self.assertEqual(
            self.client.get("/api/v1/anatomy/samples/" + a["id"] + "/wav").status_code,
            404,
        )
        self.assertEqual(
            self.post(
                "/profiles", json={"name": "bad", "sample_ids": [a["id"]]}
            ).status_code,
            404,
        )
        self.assertEqual(self.upload(160, did).status_code, 404)

    def test_oauth_state_and_bad_requests(self):
        self.assertEqual(
            self.client.get("/api/v1/auth/github", follow_redirects=False).status_code,
            303,
        )
        self.assertEqual(
            self.client.get(
                "/api/v1/auth/github/callback?code=bad&state=bad",
                follow_redirects=False,
            ).status_code,
            303,
        )
        self.register()
        r = self.post(
            "/anatomy/inspect",
            files={"file": ("bad.wav", b"invalid", "audio/wav")},
            data={"rights_confirmed": "true"},
        )
        self.assertEqual(r.status_code, 400)
        r = self.client.post(
            "/api/v1/datasets", content=b"x" * 70000, headers=self.headers
        )
        self.assertEqual(r.status_code, 413)

    def test_oauth_mocked_token_exchange(self):
        settings = replace(
            self.settings, github_id="fixture-id", github_secret="fixture-secret"
        )
        with TestClient(create_app(settings), base_url=settings.origin) as c:
            start = c.get("/api/v1/auth/github", follow_redirects=False)
            from urllib.parse import parse_qs, urlsplit

            params = parse_qs(urlsplit(start.headers["location"]).query)
            self.assertEqual(params["code_challenge_method"], ["S256"])
            state = params["state"][0]
            import httpx

            with patch("shruti_backend.auth.httpx.Client") as client:
                client.return_value.__enter__.return_value.post.return_value = (
                    httpx.Response(
                        200,
                        json={"access_token": "fake"},
                        request=httpx.Request(
                            "POST", "https://github.com/login/oauth/access_token"
                        ),
                    )
                )
                client.return_value.__enter__.return_value.get.return_value = (
                    httpx.Response(
                        200,
                        json={"id": 123, "login": "fixture"},
                        request=httpx.Request("GET", "https://api.github.com/user"),
                    )
                )
                r = c.get(
                    "/api/v1/auth/github/callback",
                    params={"code": "fixture", "state": state},
                    follow_redirects=False,
                )
                self.assertEqual(r.status_code, 303)
                self.assertEqual(r.headers["location"], settings.origin + "/dashboard")
                self.assertEqual(
                    c.get("/api/v1/auth/session").json()["user"]["github_id"], "123"
                )
                self.assertNotIn("fake", str(c.get("/api/v1/auth/session").json()))
                self.assertEqual(
                    c.get(
                        "/api/v1/auth/github/callback",
                        params={"code": "fixture", "state": state},
                        follow_redirects=False,
                    ).headers["location"],
                    settings.origin + "/signin?auth=failed",
                )

    def test_delete_and_persistent_session(self):
        self.register()
        did = self.post(
            "/datasets",
            json={"name": "Delete fixture", "language": "und", "license": "Private"},
        ).json()[0]["id"]
        a = self.upload(180, did).json()
        pid = self.post(
            "/profiles", json={"name": "Reference", "sample_ids": [a["id"]]}
        ).json()["id"]
        self.assertEqual(
            self.post(
                "/datasets/" + did + "/delete", json={"confirm": True}
            ).status_code,
            400,
        )
        self.assertEqual(
            self.post(
                "/anatomy/samples/" + a["id"] + "/delete", json={"confirm": True}
            ).status_code,
            400,
        )
        self.assertEqual(
            self.post(
                "/profiles/" + pid + "/delete", json={"confirm": True}
            ).status_code,
            200,
        )
        self.assertEqual(
            self.post(
                "/anatomy/samples/" + a["id"] + "/delete", json={"confirm": True}
            ).status_code,
            200,
        )
        self.assertEqual(
            self.post(
                "/datasets/" + did + "/delete", json={"confirm": True}
            ).status_code,
            200,
        )
        with TestClient(
            create_app(self.settings),
            base_url=self.settings.origin,
            cookies=self.client.cookies,
        ) as c:
            self.assertEqual(c.get("/api/v1/workspace").status_code, 200)
            self.assertEqual(c.get("/api/v1/workspace").json()["samples"], [])

    def test_mocked_live_pair_budget_and_evidence(self):
        from unittest.mock import MagicMock

        from shruti_backend.provider import ProviderResult

        self.register()
        self.app.state.settings = replace(
            self.settings,
            live_enabled=True,
            live_owner="local:a@example.invalid",
            tts_cap=2,
            asr_cap=2,
        )
        pair = self.post(
            "/tts/generate", json={"baseline": "एक सौ रुपये", "variant": "₹100"}
        ).json()
        execution = {
            "experiment_id": pair["id"],
            "exact_checksum": pair["checksum"],
            "independent_reviewer": "Fixture independent reviewer",
            "independent_review_confirmed": True,
            "free_credit_confirmed": True,
            "fictional_only": True,
        }
        service = MagicMock()
        meta = ProviderResult("fixture-id", 1, [], None)
        service.synthesize.side_effect = [(tone(180), meta), (tone(240), meta)]
        service.transcribe.return_value = ("Mocked transcript, not real evidence", meta)
        with (
            patch.dict(
                "os.environ",
                {
                    "SARVAM_API_KEY": "fixture-key",
                    "SARVAM_TTS_MODEL": "fixture-model",
                    "SARVAM_TTS_VOICE": "fixture-voice",
                },
            ),
            patch("shruti_backend.live.Sarvam", return_value=service),
        ):
            self.assertEqual(
                self.post(
                    "/tts/execute",
                    json={**execution, "exact_checksum": "sha256:" + "0" * 64},
                ).status_code,
                409,
            )
            self.assertEqual(service.synthesize.call_count, 0)
            r = self.post("/tts/execute", json=execution)
            self.assertEqual(r.status_code, 202, r.text)
            detail = self.client.get("/api/v1/research/pairs/" + pair["id"]).json()
            self.assertEqual(len(detail["runs"]), 2)
            self.assertTrue(all(x["stage"] == "complete" for x in detail["runs"]))
            self.assertEqual(detail["record"]["verificationStatus"], "Unverified")
            self.assertEqual(service.synthesize.call_count, 2)
            self.assertEqual(service.transcribe.call_count, 2)
            self.assertNotIn("fixture-key", str(r.json()))
            self.assertEqual(self.post("/tts/execute", json=execution).status_code, 409)
            pair2 = self.post(
                "/tts/generate", json={"baseline": "दो सौ रुपये", "variant": "₹200"}
            ).json()
            self.assertEqual(
                self.post(
                    "/tts/execute",
                    json={
                        **execution,
                        "experiment_id": pair2["id"],
                        "exact_checksum": pair2["checksum"],
                    },
                ).status_code,
                409,
            )
            self.assertEqual(service.synthesize.call_count, 2)


if __name__ == "__main__":
    unittest.main()
