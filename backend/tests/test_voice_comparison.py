"""Real local comparison of disposable PCM; provider HTTP in tests always mocked."""

from __future__ import annotations

import io
import math
import struct
import tempfile
import unittest
import wave
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from shruti_backend.comparison_lab.measure import compare_transcripts
from shruti_backend.config import Settings
from shruti_backend.foundation.jobs import process_one
from shruti_backend.foundation.providers import SarvamAdapter
from shruti_backend.main import create_app
from shruti_backend.transcription.materialize import reconcile_one


def pcm(freq, amplitude, seconds=2):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(
            b"".join(
                struct.pack(
                    "<h",
                    round(amplitude * 32767 * math.sin(i * 2 * math.pi * freq / 16000)),
                )
                for i in range(int(16000 * seconds))
            )
        )
    return f.getvalue()


class VoiceComparisonTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(t.name) / "comparison.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            smtp_host="",
            smtp_password="",
            smtp_user="",
            smtp_from="",
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=5,
            provider_key="fixture-only",
            live_enabled=True,
            live_owner="local:owner@example.invalid",
            audio_max_seconds=60,
            audio_upload_mib=4,
            audio_storage_mib=64,
        )
        for n in ("start", "close"):
            p = patch("shruti_backend.main.SharedWorker." + n)
            p.start()
            self.addCleanup(p.stop)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.a = self.client("owner")
        self.b = self.client("other")
        self.db = self.a.app.state.db
        self.wid = self.ok(
            self.post("/workspaces", {"name": "Actual fixture comparison"})
        )["id"]

    def client(self, name):
        c = TestClient(create_app(self.settings), base_url=self.settings.origin)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        r = c.post(
            "/api/v1/auth/register",
            headers=self.headers,
            json={
                "email": name + "@example.invalid",
                "password": "fixture-only-password",
                "name": name,
                "accepted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def post(self, p, b, client=None):
        return (client or self.a).post("/api/v1" + p, headers=self.headers, json=b)

    def get(self, p, client=None, **kwargs):
        return (client or self.a).get("/api/v1" + p, **kwargs)

    def ok(self, r, status=None):
        if status:
            self.assertEqual(r.status_code, status, r.text)
        else:
            self.assertIn(r.status_code, (200, 201, 202), r.text)
        return r.json()

    def upload(self, raw):
        r = self.a.post(
            "/api/v1/audio/upload",
            headers=self.headers,
            data={"workspace_id": self.wid, "rights_confirmed": "true"},
            files={"file": ("fixture.wav", raw, "audio/wav")},
        )
        return self.ok(r, 201)["items"][0]

    def make_report(self, *items, **kw):
        return self.post(
            "/comparison/run",
            {
                "inputs": [{"asset_id": x["id"]} for x in items],
                "title": "Actual PCM fixture comparison",
                "mode": "other",
                **kw,
            },
        )

    def test_objective_report_ownership_history_and_processed_audition(self):
        raw1, raw2 = pcm(180, 0.18), pcm(240, 0.05, 2.2)
        a, b = self.upload(raw1), self.upload(raw2)
        report = self.ok(self.make_report(a, b), 201)
        cid = report["id"]
        self.assertEqual(len(report["inputs"]), 2)
        self.assertEqual(len(report["pairs"]), 1)
        pair = report["pairs"][0]
        self.assertNotEqual(pair["acoustic"]["duration_ms"]["delta"], 0)
        self.assertNotEqual(pair["acoustic"]["rms_dbfs"]["delta"], 0)
        self.assertNotEqual(pair["acoustic"]["pitch_median_hz"]["delta"], 0)
        self.assertIsNone(pair["acoustic"]["speaking_rate_wpm"]["delta"])
        self.assertEqual(pair["transcript"]["status"], "unavailable")
        self.assertEqual(pair["transcript"]["entities"], {"items": [], "truncated": False})
        self.assertEqual(self.get("/comparison/" + cid, self.b).status_code, 404)
        self.assertEqual(
            self.post(
                "/comparison/" + cid + "/annotations",
                {"asset_id": a["id"], "start_ms": 0, "end_ms": 100, "text": "outsider"},
                self.b,
            ).status_code,
            404,
        )
        self.assertEqual(
            self.post(
                "/comparison/" + cid + "/annotations",
                {"asset_id": a["id"], "start_ms": -1, "end_ms": 100, "text": "invalid"},
            ).status_code,
            422,
        )
        report = self.ok(
            self.post(
                "/comparison/" + cid + "/annotations",
                {
                    "asset_id": a["id"],
                    "start_ms": 0,
                    "end_ms": 100,
                    "text": "A fixture region",
                },
            )
        )
        self.assertEqual(report["report_revision"], 1)
        ratings = {
            k: 3
            for k in (
                "clarity",
                "pronunciation",
                "naturalness",
                "listening_comfort",
                "editorial_suitability",
            )
        }
        review = {
            "asset_ids": [a["id"], b["id"]],
            "ratings": {a["id"]: ratings, b["id"]: ratings},
            "preferred_asset_id": a["id"],
            "confirms_actual_listening": True,
        }
        report = self.ok(self.post("/comparison/" + cid + "/review", review))
        self.assertEqual(report["report_revision"], 2)
        self.assertEqual(len(report["reviews"]), 1)
        self.assertEqual(
            self.ok(self.get("/comparison/" + cid + "?revision=0"))["reviews"], []
        )
        self.assertEqual(
            self.ok(self.get("/comparison/" + cid + "/export"))["payload"][
                "report_revision"
            ],
            2,
        )
        report = self.ok(
            self.post(
                "/comparison/" + cid + "/loudness-match",
                {"confirms_processed_audition": True},
            )
        )
        previews = report["processed_auditions"]
        self.assertEqual(len(previews), 2)
        self.assertAlmostEqual(
            previews[0]["measured_lufs"], previews[1]["measured_lufs"], delta=1.5
        )
        preview = previews[0]
        path = "/comparison/" + cid + "/audition/" + preview["id"]
        r = self.get(path, headers={"Range": "bytes=0-11"})
        self.assertEqual(r.status_code, 206, r.text)
        self.assertTrue(r.content.startswith(b"RIFF"))
        self.assertEqual(self.get(path, self.b).status_code, 404)
        self.assertEqual(self.a.head("/api/v1" + path).status_code, 200)
        self.assertEqual(self.get("/audio/" + a["id"] + "/download").content, raw1)
        self.assertEqual(self.get("/audio/" + b["id"] + "/download").content, raw2)
        self.assertEqual(
            self.a.delete(
                "/api/v1/audio/" + a["id"] + "?confirm=true", headers=self.headers
            ).status_code,
            409,
        )
        with self.db.connect() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM shared_jobs").fetchone()[0], 0
            )
        # Tamper with the stored report payload and verify integrity failure.
        with self.db.connect(write=True) as c:
            c.execute(
                "UPDATE comparison_lab_reports SET payload='{}' WHERE id=?", (cid,)
            )
        self.assertEqual(self.get("/comparison/" + cid).status_code, 409)

    def test_multi_inputs_duplicate_and_profile(self):
        a, b, c = [self.upload(pcm(f, 0.1)) for f in (150, 210, 300)]
        self.assertEqual(self.make_report(a, a).status_code, 422)
        report = self.ok(self.make_report(a, b, c), 201)
        self.assertEqual(len(report["pairs"]), 3)
        # A profile selector uses the concrete measured source, not averages.
        sample = self.ok(
            self.post(
                "/audio/" + a["id"] + "/inspect",
                {"language": "en-IN", "transcript": "", "dataset_id": None},
            )
        )
        profile = self.ok(
            self.post(
                "/profiles",
                {
                    "name": "Reference fixture",
                    "sample_ids": [sample["id"]],
                    "recording_condition": "Fixture",
                },
            )
        )
        resolved = self.ok(
            self.get("/comparison/profiles/" + profile["id"] + "/inputs")
        )
        self.assertEqual(resolved["items"][0]["library_asset"]["id"], a["id"])
        chosen = self.ok(
            self.post(
                "/comparison/profiles/" + profile["id"] + "/inputs",
                {
                    "sample_id": sample["id"],
                    "workspace_id": self.wid,
                    "rights_confirmed": True,
                },
            )
        )
        self.assertEqual(chosen["id"], a["id"])

    def create_transcript(self, a, text, language, starts):
        body = {
            "asset_id": a["id"],
            "language": language,
            "mode": "transcribe",
            "timestamp_granularity": "word",
            "idempotency_key": "comparison-fixture-" + a["id"],
            "permits_provider_processing": True,
            "confirms_free_credits_and_no_billing": True,
        }
        job = self.ok(self.post("/transcription/jobs", body), 202)

        def handler(req):
            self.assertEqual(req.url.host, "api.sarvam.ai")
            self.assertEqual(req.headers.get("api-subscription-key"), "fixture-only")
            return httpx.Response(
                200,
                json={
                    "transcript": text,
                    "language_code": language,
                    "words": [
                        {"text": w, "start": starts[i], "end": starts[i] + 0.09}
                        for i, w in enumerate(text.split())
                    ],
                },
            )

        self.assertTrue(
            process_one(
                self.db,
                self.settings,
                lambda s: SarvamAdapter(
                    s, httpx.MockTransport(handler), sleep=lambda _: None
                ),
            )
        )
        reconcile_one(self.db, self.settings)
        result = self.ok(self.get("/transcription/jobs/" + job["id"]))
        self.assertEqual(result["status"], "completed")
        return result["transcript_id"]

    def test_pinned_actual_word_timings_and_uncertain_entities(self):
        a, b = self.upload(pcm(170, 0.15)), self.upload(pcm(230, 0.10))
        text = "The cost is ₹12.50 today"
        ta = self.create_transcript(a, text, "en-IN", [0.1, 0.3, 0.5, 0.7, 1.0])
        tb = self.create_transcript(b, text, "en-IN", [0.2, 0.4, 0.6, 0.8, 1.1])
        body = {
            "mode": "same_script",
            "same_text_confirmed": True,
            "inputs": [
                {"asset_id": a["id"], "transcript_id": ta, "transcript_version": 1},
                {"asset_id": b["id"], "transcript_id": tb, "transcript_version": 1},
            ],
        }
        report = self.ok(self.post("/comparison/run", body), 201)
        pair = report["pairs"][0]["transcript"]
        self.assertEqual(len(pair["alignment"]), len(text.split()))
        self.assertEqual(pair["alignment"][0]["a_ms"], [100, 190])
        self.assertEqual(pair["alignment"][0]["b_ms"], [200, 290])
        self.assertIsNotNone(report["pairs"][0]["acoustic"]["speaking_rate_wpm"]["a"])
        body["inputs"][0]["transcript_id"] = tb
        self.assertEqual(self.post("/comparison/run", body).status_code, 422)
        left = {
            "text": "The cost is ₹12.50 today. Code 00123 is retained.",
            "language": "en-IN",
            "duration_ms": 2000,
            "words": [],
        }
        right = {
            "text": "The cost is ₹12.05 today. Code 123 is retained.",
            "language": "en-IN",
            "duration_ms": 2000,
            "words": [],
        }
        r = compare_transcripts(left, right, same_text_confirmed=True)
        self.assertTrue(
            any(x["status"] == "candidate_difference" for x in r["entities"]["items"])
        )
        self.assertTrue(
            any(
                x["a"] and x["a"]["normalized"] == "00123"
                for x in r["entities"]["items"]
            )
        )
        self.assertFalse(r["alignment"])
        right["language"] = "hi-IN"
        cross = compare_transcripts(left, right, same_text_confirmed=True)
        self.assertFalse(cross["alignment"])
        self.assertFalse(cross["diff"])

    def test_masked_independent_listener_exact_audio_and_locked_reveal(self):
        import hashlib
        import json

        a,b=self.upload(pcm(180,.18)),self.upload(pcm(240,.05))
        cid=self.ok(self.make_report(a,b),201)["id"]
        route="/comparison/"+cid+"/blind-sessions"
        body={"asset_ids":[a["id"],b["id"]],"playback":"analysis","confirms_rights_to_share":True}
        self.assertEqual(self.post(route,body,self.b).status_code,404)
        self.assertEqual(self.post(route,{**body,"confirms_rights_to_share":False}).status_code,422)
        invite=self.ok(self.post(route,body),201)
        iid=invite["id"];path="/comparison/blind/"+iid
        self.assertNotIn("revealed_manifest", invite)
        self.assertEqual(self.get(path,self.b).status_code,404)
        claim={"code":invite["invitation_code"],"accepts_private_audio":True}
        self.assertEqual(self.post("/comparison/blind/claim",claim).status_code,403)
        claimed=self.ok(self.post("/comparison/blind/claim",claim,self.b))
        self.assertFalse(claimed["submitted"])
        self.assertEqual([clip["slot"] for clip in claimed["clips"]],["A","B"])
        self.assertNotIn(a["id"],json.dumps(claimed))
        self.assertNotIn(b["id"],json.dumps(claimed))
        self.assertNotIn("revealed_manifest",claimed)
        other=self.client("third")
        self.assertEqual(self.post("/comparison/blind/claim",claim,other).status_code,404)
        self.assertEqual(self.get(path+"/audio/A",other).status_code,404)
        history=self.ok(self.get(route))["items"]
        self.assertNotIn("revealed_manifest",history[0])
        self.assertNotIn("invitation_code",history[0])
        self.assertEqual(self.get("/comparison/"+cid,self.b).status_code,404)
        rates={k:3 for k in ("clarity","pronunciation","naturalness","listening_comfort","editorial_suitability")}
        submission={"ratings":{"A":rates,"B":rates},"preferred_clip":"equal","notes":"Isolated fixture observation, not a real speech study",
                    "confirms_actual_listening":True,"attests_independence":True,"saw_source_mapping_early":False}
        self.assertEqual(self.post(path+"/submit",submission,self.b).status_code,409)
        raw={}
        for slot in ("A","B"):
            r=self.get(path+"/audio/"+slot,self.b,headers={"Range":"bytes=0-15"})
            self.assertEqual(r.status_code,206)
            self.assertNotIn("etag",r.headers)
            self.assertIn("clip-"+slot+".wav",r.headers["Content-Disposition"])
            r=self.get(path+"/audio/"+slot,self.b)
            self.assertEqual(r.status_code,200)
            self.assertTrue(r.content.startswith(b"RIFF"))
            raw[slot]=hashlib.sha256(r.content).hexdigest()
        reveal=self.ok(self.post(path+"/submit",submission,self.b))
        self.assertTrue(reveal["submitted"])
        self.assertEqual(reveal["eligibility"],"masked_order_attested")
        manifest=reveal["revealed_manifest"]
        self.assertEqual({x["asset_id"] for x in manifest["clips"].values()},{a["id"],b["id"]})
        for slot in ("A","B"):
            self.assertEqual(raw[slot],manifest["clips"][slot]["playback_sha"])
        from shruti_backend.db import digest,dumps
        self.assertEqual(digest(dumps(manifest)),invite["manifest_commitment"])
        self.assertEqual(self.post(path+"/submit",submission,self.b).status_code,409)
        owner=self.ok(self.get("/comparison/"+cid))
        self.assertEqual(owner["blind_listening_sessions"][0]["review_checksum"],reveal["review_checksum"])
        exported=self.ok(self.get("/comparison/"+cid+"/export"))
        self.assertEqual(exported["payload"]["blind_listening_sessions"][0]["review_checksum"],reveal["review_checksum"])
        self.assertTrue(self.ok(self.post(route+"/"+iid+"/revoke",{}))["retains_submitted_evidence"])
        self.assertEqual(self.get(path+"/audio/B",self.b).status_code,404)
        self.assertEqual(self.ok(self.get(route))["items"][0]["review_checksum"],reveal["review_checksum"])

    def test_masked_gain_matched_audition_unblinded_disclosure(self):
        a,b=self.upload(pcm(180,.18)),self.upload(pcm(240,.05))
        cid=self.ok(self.make_report(a,b),201)["id"]
        self.assertEqual(self.post("/comparison/"+cid+"/blind-sessions",{"asset_ids":[a["id"],b["id"]],"playback":"loudness_matched",
                       "confirms_rights_to_share":True}).status_code,409)
        report=self.ok(self.post("/comparison/"+cid+"/loudness-match",{"confirms_processed_audition":True}))
        self.assertEqual(len(report["processed_auditions"]),2)
        invite=self.ok(self.post("/comparison/"+cid+"/blind-sessions",{"asset_ids":[a["id"],b["id"]],"playback":"loudness_matched",
                       "confirms_rights_to_share":True}),201)
        study=self.ok(self.post("/comparison/blind/claim",{"code":invite["invitation_code"],"accepts_private_audio":True},self.b))
        path="/comparison/blind/"+study["id"]
        for slot in ("A","B"):
            self.assertEqual(self.get(path+"/audio/"+slot,self.b).status_code,200)
        rates={k:3 for k in ("clarity","pronunciation","naturalness","listening_comfort","editorial_suitability")}
        result=self.ok(self.post(path+"/submit",{"ratings":{"A":rates,"B":rates},"preferred_clip":"A","notes":"Unblinded fixture",
                    "confirms_actual_listening":True,"attests_independence":True,"saw_source_mapping_early":True},self.b))
        self.assertEqual(result["eligibility"],"unblinded")
        self.assertEqual(result["revealed_manifest"]["playback"],"loudness_matched")
