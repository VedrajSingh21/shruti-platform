"""Private isolated calibration fixtures; no fixture is production media."""

from __future__ import annotations

import io
import tempfile
import unittest
import wave
from dataclasses import replace
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from shruti_backend.config import Settings
from shruti_backend.db import Database
from shruti_backend.main import create_app
from shruti_backend.voice_anatomy import service
from shruti_backend.voice_anatomy.dsp import pitch_track


def wav(samples, rate=16000, channels=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        w.writeframes(np.asarray(samples, dtype="<i2").tobytes())
    return out.getvalue()


def sine(hz, second=1, rate=16000, amp=10000):
    return np.round(
        np.sin(np.arange(rate * second) * 2 * np.pi * hz / rate) * amp
    ).astype("<i2")


class VoiceAnatomyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        settings = replace(
            Settings.load(),
            database=Path(tmp.name) / "anatomy.db",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            live_enabled=False,
            foundation_enabled=False,
            audio_upload_mib=16,
            audio_max_seconds=120,
            audio_storage_mib=100,
        )
        self.settings = settings
        self.h = {"Origin": settings.origin, "X-Shruti-Request": "1"}
        self.a = self.client("owner")
        self.b = self.client("other")
        self.wid = self.post("/workspaces", {"name": "Audio"}).json()["id"]
        self.db = self.a.app.state.db

    def client(self, name):
        c = TestClient(create_app(self.settings), base_url=self.settings.origin)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        r = c.post(
            "/api/v1/auth/register",
            headers=self.h,
            json={
                "email": name + "@example.invalid",
                "name": name,
                "password": "fixture-password-only",
                "accepted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def post(self, path, body):
        return self.a.post("/api/v1" + path, headers=self.h, json=body)

    def put(self, raw, name="fixture.wav"):
        r = self.a.post(
            "/api/v1/audio/upload",
            headers=self.h,
            data={
                "workspace_id": self.wid,
                "rights_confirmed": "true",
                "declared_source": "uploaded",
            },
            files=[("files", (name, raw, "audio/wav"))],
        )
        self.assertIn(r.status_code, (200, 201), r.text)
        self.assertEqual(len(r.json()["items"]), 1, r.text)
        return r.json()["items"][0]

    def analyze(self, asset, **kwargs):
        r = self.post("/anatomy/analyze", {"asset_id": asset["id"], **kwargs})
        self.assertEqual(r.status_code, 200, r.text[:400])
        return r.json()

    def test_actual_pitch_and_native_loudness_cache_and_revision(self):
        a = self.put(
            wav(np.concatenate([sine(180), np.zeros(3200, dtype="<i2"), sine(180)]))
        )
        b = self.put(wav(sine(330, amp=6000)))
        x, y = self.analyze(a), self.analyze(b)
        self.assertAlmostEqual(x["summary"]["pitch_median_hz"], 180, delta=4)
        self.assertAlmostEqual(y["summary"]["pitch_median_hz"], 330, delta=5)
        self.assertGreater(x["summary"]["pause_duration_ms"], 100)
        self.assertGreater(x["summary"]["pause_duration_median_ms"],100)
        self.assertIsNone(x["summary"]["pause_duration_sd_ms"])
        self.assertIsNone(y["summary"]["pause_duration_median_ms"])
        self.assertIsNone(y["summary"]["breath_candidate_duration_sd_ms"])
        self.assertGreater(x["summary"]["peak_dbfs"], y["summary"]["peak_dbfs"])
        self.assertIsNotNone(x["summary"]["integrated_lufs"])
        self.assertNotEqual(x["spectrogram"]["db"], y["spectrogram"]["db"])
        self.assertNotEqual(x["mel_spectrogram"]["db"], y["mel_spectrogram"]["db"])
        self.assertIsNone(x["summary"]["speaking_rate_wpm"])
        self.assertEqual(self.analyze(a)["id"], x["id"])
        db = Database(self.settings.database)
        with db.connect() as c:
            uid = c.execute(
                "SELECT owner FROM voice_analyses WHERE id=?", (x["id"],)
            ).fetchone()[0]
        self.assertEqual(
            service.get_analysis(db, uid, x["id"])["payload_checksum"],
            x["payload_checksum"],
        )
        path = "/api/v1/anatomy/analyses/" + x["id"]
        self.assertEqual(self.b.get(path).status_code, 404)
        self.assertEqual(
            self.b.post(
                "/api/v1/anatomy/analyze", headers=self.h, json={"asset_id": a["id"]}
            ).status_code,
            404,
        )
        for suffix in ("waveform", "spectrogram", "pitch", "events"):
            self.assertEqual(self.a.get(path + "/" + suffix).status_code, 200)
        r = self.a.get(path + "/region?start_ms=100&end_ms=300")
        self.assertEqual(r.status_code, 200)
        with wave.open(io.BytesIO(r.content), "rb") as w:
            self.assertEqual(w.getnframes(), 3200)
        r = self.post(
            "/anatomy/analyses/" + x["id"] + "/annotations",
            {
                "start_ms": 100,
                "end_ms": 200,
                "kind": "note",
                "note": "Measured example annotation.",
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        saved = self.post(
            "/anatomy/analyses/" + x["id"] + "/experiment",
            {"title": "Calibration analysis"},
        )
        self.assertEqual(saved.status_code, 201, saved.text)
        self.assertEqual(
            self.a.get("/api/v1/experiments/" + saved.json()["id"]).status_code, 200
        )
        self.assertEqual(
            self.a.get(path).json()["annotations"][0]["note"],
            "Measured example annotation.",
        )

    def test_silent_stereo_clipping_and_integrity(self):
        silent = self.put(wav(np.zeros(8000, dtype="<i2"), rate=8000))
        a = self.analyze(silent)
        self.assertTrue(all(p["hz"] is None for p in a["pitch"]))
        self.assertIsNone(a["summary"]["pitch_median_hz"])
        self.assertIsNone(a["summary"]["integrated_lufs"])
        self.assertIsNone(a["summary"]["rms_dbfs"])
        self.assertTrue(all(v == -100 for row in a["spectrogram"]["db"] for v in row))
        stereo = np.column_stack(
            (np.full(44100, 32767, dtype="<i2"), sine(215, rate=44100))
        ).reshape(-1)
        b = self.put(wav(stereo, rate=44100, channels=2))
        analysis = self.analyze(b)
        self.assertEqual(analysis["metadata"]["channels"], 2)
        self.assertEqual(analysis["metadata"]["sample_rate"], 44100)
        self.assertAlmostEqual(
            analysis["summary"]["clipping_fraction"], 0.5, delta=0.001
        )
        self.assertEqual(
            analysis["summary"]["sample_metrics_scope"], "native decoded channels"
        )
        with self.db.connect(write=True) as c:
            c.execute(
                "UPDATE library_audio SET checksum=? WHERE id=?", ("0" * 64, b["id"])
            )
        self.assertEqual(
            self.a.get("/api/v1/anatomy/analyses/" + analysis["id"]).status_code, 409
        )

    def test_candidate_review_not_auto_faked_and_long_audio_bounded(self):
        rng = np.random.default_rng(8)
        noise = (rng.integers(-1500, 1500, 3200)).astype("<i2")
        asset = self.put(wav(np.concatenate([sine(220), noise, sine(220)])))
        data = self.analyze(asset)
        events = data["events"]
        candidates = [e for e in events if e["kind"] == "candidate_breath"]
        self.assertTrue(candidates, events)
        e = candidates[0]
        self.assertTrue(e["candidate_only"])
        self.assertEqual(data["annotations"], [])
        body = {
            "start_ms": int(e["start_ms"]),
            "end_ms": int(e["end_ms"]),
            "kind": "breath_confirmed",
            "note": "Test-only human-style decision, not a natural sound observation.",
            "event_id": e["id"],
            "listened_confirmed": True,
        }
        not_listened = dict(body, listened_confirmed=False)
        self.assertEqual(
            self.post(
                "/anatomy/analyses/" + data["id"] + "/annotations", not_listened
            ).status_code,
            422,
        )
        r = self.post("/anatomy/analyses/" + data["id"] + "/annotations", body)
        self.assertEqual(r.status_code, 201, r.text)
        new = self.a.get("/api/v1/anatomy/analyses/" + data["id"]).json()
        self.assertEqual(new["payload_checksum"], data["payload_checksum"])
        self.assertEqual(new["annotations"][0]["kind"], "breath_confirmed")
        self.assertEqual(new["events"], events)
        long = self.put(wav(np.tile(sine(200), 65)))
        x = self.analyze(long)
        self.assertEqual(x["summary"]["duration_ms"], 65000)
        self.assertLessEqual(len(x["waveform"]), 2400)
        self.assertLessEqual(len(x["pitch"]), 2400)
        self.assertLessEqual(len(x["spectrogram"]["db"]), 700)

    def test_pinned_transcript_rate_and_zoom(self):
        from shruti_backend.db import digest, dumps, ident, now
        from shruti_backend.transcription.versions import save_version

        asset = self.put(wav(sine(200, second=3)))
        other = self.put(wav(sine(250, second=3)))
        request, transcript = ident(), ident()
        # Isolated fixture: use the real immutable transcript ledger versioning writer.
        # It emulates already ingested human-corrected transcript metadata, not a live provider response.
        with self.db.connect(write=True) as c:
            uid = c.execute(
                "SELECT owner FROM library_audio WHERE id=?", (asset["id"],)
            ).fetchone()[0]
            c.execute(
                """INSERT INTO transcription_requests(id,owner,workspace,source_asset,source_sha,analysis_sha,duration_ms,configuration,fingerprint,created)
                       VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    request,
                    uid,
                    self.wid,
                    asset["id"],
                    asset["checksum"],
                    asset["analysis_checksum"],
                    3000,
                    dumps({}),
                    digest("fixture"),
                    now(),
                ),
            )
            c.execute(
                "INSERT INTO transcripts VALUES(?,?,?,?,?,?,?)",
                (transcript, request, uid, self.wid, 1, now(), now()),
            )
            save_version(
                c,
                transcript,
                1,
                None,
                {
                    "kind": "human_corrected",
                    "language": "en-IN",
                    "title": "Test transcript",
                    "text": "one two three four five six",
                    "words": [],
                    "cues": [],
                    "metadata": {"fixture": True},
                },
            )
        result = self.analyze(asset, transcript_id=transcript, transcript_version=1)
        self.assertEqual(result["summary"]["speaking_rate_wpm"], 120)
        self.assertEqual(result["summary"]["transcript_word_count"], 6)
        self.assertNotEqual(self.analyze(asset)["id"], result["id"])
        bad = self.post(
            "/anatomy/analyze",
            {
                "asset_id": other["id"],
                "transcript_id": transcript,
                "transcript_version": 1,
            },
        )
        self.assertEqual(bad.status_code, 409, bad.text)
        zoom = self.a.get(
            "/api/v1/anatomy/analyses/"
            + result["id"]
            + "/waveform?start_ms=250&end_ms=260"
        )
        self.assertEqual(zoom.status_code, 200, zoom.text)
        self.assertEqual(len(zoom.json()["waveform"]), 160)
        self.assertEqual(zoom.json()["waveform"][0][0], 250)

    def test_aperiodic_pitch_is_missing(self):
        rng = np.random.default_rng(9)
        signal = rng.normal(0, 0.15, 16000).astype(np.float32)
        result = pitch_track(signal, 320)
        self.assertLess(sum(p["hz"] is not None for p in result), 3)

    def test_descriptive_variation_is_measured_not_a_naturalness_score(self):
        # Calibrated fixture only: two known different silent intervals.
        a=self.put(wav(np.concatenate([sine(180),np.zeros(3200,dtype="<i2"),sine(180),
                           np.zeros(9600,dtype="<i2"),sine(180)])))
        r=self.analyze(a)["summary"]
        self.assertEqual(r["pause_count"],2)
        self.assertAlmostEqual(r["pause_duration_median_ms"],400,delta=30)
        self.assertAlmostEqual(r["pause_duration_sd_ms"],200,delta=30)
        self.assertGreater(r["pause_fraction"],0.15)
        self.assertLess(r["pause_fraction"],0.25)
        self.assertNotIn("naturalness_score",r)
        self.assertIn("unvalidated candidates",r["event_variation_scope"])
