"""Private fixture-only actual PCM transformations and provenance validation."""

import io
import tempfile
import unittest
import wave
from dataclasses import replace
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from shruti_backend.audio_library.store import ingest
from shruti_backend.config import Settings
from shruti_backend.db import Database, digest
from shruti_backend.main import create_app


def fixture(rate=16000, channels=1, pitch=220):
    t = np.arange(rate * 2) / rate
    x = (np.sin(2 * np.pi * pitch * t) * 6000).astype("<i2")
    x[rate // 2 : rate] = 0
    if channels == 2:
        x = np.stack((x, x // 2), axis=-1)
    b = io.BytesIO()
    with wave.open(b, "wb") as f:
        f.setnchannels(channels)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(x.tobytes())
    return b.getvalue()


def pcm(raw):
    with wave.open(io.BytesIO(raw), "rb") as f:
        return np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").reshape(
            -1, f.getnchannels()
        )


class AudioRefinementTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(self.tmp.name) / "editor.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            live_enabled=False,
            foundation_enabled=False,
            foundation_call_cap=0,
            audio_max_seconds=30,
            audio_upload_mib=4,
            audio_storage_mib=128,
        )
        self.app = create_app(self.settings)
        self.h = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.a = TestClient(self.app, base_url=self.settings.origin)
        self.a.__enter__()
        self.addCleanup(self.a.__exit__, None, None, None)
        self.b = TestClient(self.app, base_url=self.settings.origin)
        self.b.__enter__()
        self.addCleanup(self.b.__exit__, None, None, None)
        for c, n in [(self.a, "owner"), (self.b, "outside")]:
            self.ok(
                c.post(
                    "/api/v1/auth/register",
                    headers=self.h,
                    json={
                        "name": n,
                        "email": n + "@example.invalid",
                        "password": "fixture-safe-passphrase",
                        "accepted": True,
                    },
                )
            )
        self.w = self.ok(self.post("/workspaces", {"name": "Audio desk"}), 201)["id"]
        self.w2 = self.ok(self.post("/workspaces", {"name": "Other desk"}), 201)["id"]
        self.raw = fixture()
        self.asset = self.upload(self.raw)
        self.second = self.upload(fixture(pitch=440))

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def post(self, path, body, c=None):
        return (c or self.a).post("/api/v1" + path, headers=self.h, json=body)

    def get(self, path, c=None):
        return (c or self.a).get("/api/v1" + path)

    def upload(self, raw, w=None):
        r = self.a.post(
            "/api/v1/audio/upload",
            headers=self.h,
            files={"files": ("fixture.wav", raw, "audio/wav")},
            data={
                "workspace_id": w or self.w,
                "rights_confirmed": "true",
                "declared_source": "human_reference",
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["items"][0]

    def body(self, op, **kw):
        return {
            "asset_id": self.asset["id"],
            "operation": op,
            "start_ms": 0,
            "end_ms": None,
            "crossfade_ms": 0,
            "confirm_rights": True,
            "disclose_edit": True,
            **kw,
        }

    def saved(self, body):
        return self.ok(self.post("/audio/edit", body), 201)["outputs"]

    def download(self, a):
        r = self.get("/audio/" + a["id"] + "/download")
        self.assertEqual(r.status_code, 200)
        return r.content

    def test_preview_commit_gain_exact_region_history_and_restore(self):
        body = self.body("gain", start_ms=0, end_ms=400, parameter=6)
        preview = self.post("/audio/edit/preview", body)
        self.assertEqual(preview.status_code, 200, preview.text[:100])
        self.assertEqual(
            preview.headers["X-Shruti-Preview-Checksum"], digest(preview.content)
        )
        self.assertEqual(
            self.get("/audio/" + self.asset["id"] + "/versions").json()["versions"][0][
                "id"
            ],
            self.asset["id"],
        )
        self.assertEqual(
            len(
                self.get("/audio/" + self.asset["id"] + "/versions").json()["versions"]
            ),
            1,
        )
        out = self.saved(
            {**body, "preview_checksum": preview.headers["X-Shruti-Preview-Checksum"]}
        )[0]
        self.assertEqual(self.download(out), preview.content)
        self.assertLess(float(preview.headers["X-Shruti-Preview-Rms-Dbfs"]), 0)
        self.assertLess(float(preview.headers["X-Shruti-Preview-Peak-Dbfs"]), 0)
        self.assertEqual(self.download(self.asset), self.raw)
        original = pcm(self.raw)
        edited = pcm(preview.content)
        self.assertTrue(np.array_equal(original[6400:], edited[6400:]))
        self.assertGreater(
            np.max(np.abs(edited[:6400])), 1.9 * np.max(np.abs(original[:6400]))
        )
        self.assertEqual(out["parent"], self.asset["id"])
        self.assertEqual(out["version"], 2)
        self.assertEqual(out["source_type"], "processed")
        self.assertIn("not the original", out["description"])
        h = self.ok(self.get("/audio/" + out["id"] + "/edit-history"))
        self.assertEqual(h["operations"][0]["outputs"][0]["checksum"], out["checksum"])
        restored = self.ok(
            self.post(
                "/audio/" + out["id"] + "/restore",
                {
                    "version_id": self.asset["id"],
                    "confirm_rights": True,
                    "disclose_edit": True,
                },
            ),
            201,
        )["outputs"][0]
        self.assertEqual(self.download(restored), self.raw)
        self.assertEqual(restored["version"], 3)
        self.assertEqual(
            len(
                self.ok(self.get("/audio/" + restored["id"] + "/edit-history"))[
                    "operations"
                ]
            ),
            2,
        )
        self.assertEqual(
            self.get("/audio/" + restored["id"] + "/edit-history", self.b).status_code,
            404,
        )
        self.assertEqual(
            self.a.delete(
                "/api/v1/audio/" + out["id"] + "?confirm=true", headers=self.h
            ).status_code,
            409,
        )
        self.assertEqual(Database(self.settings.database).path, self.settings.database)

    def test_split_trim_join_silence_and_pause_measurements(self):
        split = self.saved(self.body("split", start_ms=750))
        self.assertEqual([x["duration_ms"] for x in split], [750, 1250])
        self.assertEqual([x["parent"] for x in split], [self.asset["id"]] * 2)
        self.assertTrue(
            np.array_equal(
                np.concatenate([pcm(self.download(x)) for x in split]), pcm(self.raw)
            )
        )
        trim = self.saved(self.body("trim", start_ms=200, end_ms=600))[0]
        self.assertEqual(trim["duration_ms"], 400)
        joined = self.saved(
            self.body("join", secondary_asset_id=self.second["id"], crossfade_ms=100)
        )[0]
        self.assertEqual(joined["duration_ms"], 3900)
        inserted = self.saved(self.body("insert_silence", start_ms=200, parameter=200))[
            0
        ]
        self.assertEqual(inserted["duration_ms"], 2200)
        self.assertTrue(np.all(pcm(self.download(inserted))[3200:6400] == 0))
        shorter = self.saved(
            self.body(
                "shorten_silence",
                start_ms=500,
                end_ms=1000,
                parameter=200,
                listened_to_region=True,
            )
        )[0]
        self.assertEqual(shorter["duration_ms"], 1700)
        longer = self.saved(
            self.body(
                "extend_pause",
                start_ms=500,
                end_ms=1000,
                parameter=300,
                listened_to_region=True,
            )
        )[0]
        self.assertEqual(longer["duration_ms"], 2300)
        self.assertEqual(
            self.post(
                "/audio/edit",
                self.body(
                    "shorten_silence",
                    start_ms=0,
                    end_ms=300,
                    parameter=100,
                    listened_to_region=True,
                ),
            ).status_code,
            422,
        )

    def test_tempo_loudness_fades_breath_and_replacement(self):
        speed = self.saved(self.body("speed", parameter=1.5))[0]
        self.assertTrue(1100 < speed["duration_ms"] < 1500)
        stretch = self.saved(
            self.body("time_stretch", start_ms=1000, end_ms=1800, parameter=0.8)
        )[0]
        self.assertTrue(2050 < stretch["duration_ms"] < 2350)
        breath = self.saved(
            self.body(
                "breath_duration",
                start_ms=1000,
                end_ms=1500,
                parameter=700,
                listened_to_region=True,
            )
        )[0]
        self.assertTrue(2050 < breath["duration_ms"] < 2350)
        quiet = self.saved(
            self.body(
                "breath_gain",
                start_ms=1000,
                end_ms=1500,
                parameter=-6,
                listened_to_region=True,
            )
        )[0]
        self.assertLess(np.max(np.abs(pcm(self.download(quiet))[16000:24000])), 3500)
        fade = self.saved(self.body("fade_in", start_ms=0, end_ms=400))[0]
        self.assertLess(np.max(np.abs(pcm(self.download(fade))[:1000])), 2000)
        fadeout = self.saved(self.body("fade_out", start_ms=1200, end_ms=1600))[0]
        self.assertLess(np.max(np.abs(pcm(self.download(fadeout))[24600:25600])), 2000)
        loud = self.saved(self.body("loudness_normalize", parameter=-16))[0]
        self.assertNotEqual(loud["checksum"], self.asset["checksum"])
        # Mark only disposable isolated fixture PCM as the provider result to
        # exercise replacement storage; no production artifact or live claim.
        db = self.app.state.db
        with db.connect() as c:
            uid = c.execute(
                "SELECT owner FROM library_audio WHERE id=?", (self.asset["id"],)
            ).fetchone()[0]
        generated = ingest(
            db,
            self.settings,
            uid,
            self.w,
            io.BytesIO(fixture(pitch=330)),
            "fixture-generated.wav",
            source_type="provider_generated",
            declared_source="ai_generated",
        )
        replaced = self.saved(
            self.body(
                "replace_region",
                start_ms=1000,
                end_ms=1700,
                secondary_asset_id=generated["id"],
            )
        )[0]
        self.assertEqual(replaced["duration_ms"], 3300)
        self.assertEqual(replaced["declared_source"], "ai_generated")
        self.assertEqual(
            self.post(
                "/audio/edit",
                self.body(
                    "replace_region",
                    start_ms=1000,
                    end_ms=1200,
                    secondary_asset_id=self.second["id"],
                ),
            ).status_code,
            422,
        )

    def test_isolation_stale_preview_and_stereo(self):
        body = self.body("gain", start_ms=20, end_ms=120, parameter=2)
        self.assertEqual(self.post("/audio/edit", body, self.b).status_code, 404)
        self.assertEqual(
            self.post("/audio/edit", {**body, "confirm_rights": False}).status_code, 422
        )
        self.assertEqual(
            self.post(
                "/audio/edit", {**body, "preview_checksum": "a" * 64}
            ).status_code,
            409,
        )
        self.assertEqual(
            self.post(
                "/audio/edit", self.body("trim", start_ms=200, end_ms=200)
            ).status_code,
            422,
        )
        self.assertEqual(
            self.post(
                "/audio/edit",
                self.body("breath_gain", start_ms=100, end_ms=200, parameter=2),
            ).status_code,
            422,
        )
        other = self.upload(fixture(pitch=555), self.w2)
        self.assertEqual(
            self.post(
                "/audio/edit", self.body("join", secondary_asset_id=other["id"])
            ).status_code,
            404,
        )
        stereo = self.upload(fixture(rate=44100, channels=2))
        res = self.saved(
            self.body(
                "gain", asset_id=stereo["id"], start_ms=20, end_ms=120, parameter=2
            )
        )[0]
        self.assertEqual(res["sample_rate"], 44100)
        self.assertEqual(res["channels"], 2)
        with self.app.state.db.connect(write=True) as c:
            blob = c.execute(
                "SELECT original FROM library_audio WHERE id=?", (self.asset["id"],)
            ).fetchone()[0]
            c.execute(
                "UPDATE library_media SET checksum=? WHERE id=?", ("b" * 64, blob)
            )
        self.assertEqual(self.post("/audio/edit/preview", body).status_code, 409)
