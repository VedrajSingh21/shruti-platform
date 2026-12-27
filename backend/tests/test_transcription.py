"""Transcription regression tests. All provider/storage HTTP is mocked."""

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
from shruti_backend.foundation.jobs import process_one
from shruti_backend.foundation.providers import SarvamAdapter
from shruti_backend.foundation.contracts import ASR
from shruti_backend.transcription.provider_result import normalize
from shruti_backend.provider import ProviderError
from shruti_backend.main import create_app
from shruti_backend.transcription.materialize import reconcile_one


def wav(seconds=2):
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(b"\x01\x00" * int(16000 * seconds))
    return f.getvalue()


class TranscriptionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(temp.name) / "stt.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            smtp_host="",
            smtp_user="",
            smtp_password="",
            smtp_from="",
            live_enabled=True,
            live_owner="local:stt@example.invalid",
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=20,
            provider_key="fixture-only-asr-key",
            asr_batch_storage_host="",
            asr_batch_free_credits=False,
        )
        for name in ("start", "close"):
            p = patch("shruti_backend.main.SharedWorker." + name)
            p.start()
            self.addCleanup(p.stop)
        self.a = self.client("stt")
        self.b = self.client("other")
        self.db = self.a.app.state.db
        self.wid = self.post("/workspaces", {"name": "Transcription test"}).json()["id"]
        self.calls = []

    @property
    def headers(self):
        return {"Origin": self.settings.origin, "X-Shruti-Request": "1"}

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

    def post(self, path, body, client=None):
        return (client or self.a).post(
            "/api/v1" + path, headers=self.headers, json=body
        )

    def get(self, path, client=None):
        return (client or self.a).get("/api/v1" + path)

    def upload(self, seconds=2):
        r = self.a.post(
            "/api/v1/audio/upload",
            headers=self.headers,
            data={"workspace_id": self.wid, "rights_confirmed": "true"},
            files={"file": ("fixture.wav", wav(seconds), "audio/wav")},
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["items"][0]["id"]

    def body(self, aid, key="stt-request-key", **extra):
        return {
            "asset_id": aid,
            "language": "unknown",
            "mode": "codemix",
            "timestamp_granularity": "word",
            "idempotency_key": key,
            "permits_provider_processing": True,
            "confirms_free_credits_and_no_billing": True,
            **extra,
        }

    def submit(self, aid, key="stt-request-key", **extra):
        r = self.post("/transcription/jobs", self.body(aid, key, **extra))
        self.assertEqual(r.status_code, 202, r.text)
        return r.json()

    def execute(
        self,
        result=None,
        status=200,
        settings=None,
        handler=None,
        storage=None,
        db=None,
    ):
        def checked(req):
            self.calls.append(req.url.path)
            self.assertEqual(req.url.host, "api.sarvam.ai")
            self.assertEqual(
                req.headers.get("api-subscription-key"), self.settings.provider_key
            )
            if handler:
                return handler(req)
            self.assertIn(b'name="timestamp_granularity"', req.content)
            self.assertIn(b'name="language_code"', req.content)
            return httpx.Response(
                status,
                json=result
                if result is not None
                else {
                    "transcript": "First word",
                    "language_code": "hi-IN",
                    "words": [
                        {"text": "First", "start": 0.2, "end": 0.5},
                        {"text": "word", "start": 0.7, "end": 1.1},
                    ],
                },
            )

        return process_one(
            db or self.db,
            settings or self.settings,
            lambda s: SarvamAdapter(
                s,
                httpx.MockTransport(checked),
                sleep=lambda _: None,
                storage_transport=httpx.MockTransport(storage) if storage else None,
            ),
        )

    def reconcile(self, settings=None):
        for _ in range(100):
            if not reconcile_one(self.db, settings or self.settings):
                return
        self.fail("reconciliation failed to converge")

    def detail(self, jid):
        r = self.get("/transcription/jobs/" + jid)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def open_transcript(self, jid):
        self.reconcile()
        j = self.detail(jid)
        self.assertEqual(j["status"], "completed", j)
        r = self.get("/transcripts/" + j["transcript_id"])
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def patch(self, t, **changes):
        r = t["revision"]
        body = {
            "expected_version": t["current_version"],
            "kind": "human_corrected",
            "title": r["title"],
            "language": r["language"],
            "text": r["text"],
            "cues": [
                {k: c[k] for k in ("text", "start_ms", "end_ms", "speaker")}
                for c in r["cues"]
            ],
            **changes,
        }
        return self.a.patch(
            "/api/v1/transcripts/" + t["id"], headers=self.headers, json=body
        )

    def test_documented_eof_rounding_keeps_exact_provider_value(self):
        op=ASR(operation="speech_recognition",asset_id="a"*32,language="hi-IN",timestamp_granularity="segment")
        duration=3.1573125
        result=normalize({"transcript":"actual text","segments":[{"text":"actual text","start":0.0,"end":3.16}]},op,duration)
        row=result["segments"][0]
        self.assertEqual(row["end"],duration)
        self.assertEqual(row["timing_adjustment"]["reported_end"],3.16)
        self.assertEqual(row["timing_adjustment"]["reason"],"provider_rounding_at_audio_boundary")
        with self.assertRaises(ProviderError):
            normalize({"transcript":"actual text","segments":[{"text":"actual text","start":0.0,"end":3.3}]},op,duration)
        with self.assertRaises(ProviderError):
            normalize({"transcript":"actual text","segments":[{"text":"actual text","start":-0.1,"end":3.16}]},op,duration)
        op=op.model_copy(update={"timestamp_granularity":"word"})
        row=normalize({"transcript":"test","words":[{"text":"test","start":0.0,"end":3.1575}]},op,duration)["words"][0]
        self.assertEqual(row["timing_adjustment"]["reported_end"],3.1575)
        self.assertEqual(row["end"],duration)
        with self.assertRaises(ProviderError):
            normalize({"transcript":"test","words":[{"text":"test","start":0.0,"end":3.16}]},op,duration)

    def test_bounded_segment_rounding_materializes_with_provenance(self):
        aid=self.upload(seconds=1.9975)
        j=self.submit(aid,timestamp_granularity="segment")
        self.execute(result={
            "transcript":"A test segment",
            "language_code":"hi-IN",
            "segments":[{"text":"A test segment","start":0.0,"end":2.0}],
        })
        t=self.open_transcript(j["id"])
        revision=t["revision"]
        self.assertEqual(revision["text"],"A test segment")
        self.assertEqual(revision["cues"][0]["provenance"],"provider_segment_boundary_clamped")
        adjusted=revision["metadata"]["provider_parts"][0]["timing_adjustments"][0]
        self.assertEqual(adjusted["reported_end"],2.0)
        self.assertAlmostEqual(adjusted["bounded_end"],1.9975)
        self.assertLessEqual(revision["cues"][0]["end_ms"],1998)

    def test_short_real_contract_original_edit_exports_and_isolation(self):
        aid = self.upload()
        job = self.submit(aid)
        # Replay request even across an independent key while processing.
        self.assertEqual(self.submit(aid, "duplicate-key")["id"], job["id"])
        self.assertEqual(
            self.get("/transcription/jobs/" + job["id"], self.b).status_code, 404
        )
        self.assertTrue(self.execute())
        t = self.open_transcript(job["id"])
        r = t["revision"]
        tid = t["id"]
        self.assertEqual(r["text"], "First word")
        self.assertEqual(r["language"], "hi-IN")
        self.assertEqual(r["words"][1]["start_ms"], 700)
        self.assertEqual(r["cues"][0]["start_ms"], 200)
        self.assertEqual(r["cues"][0]["end_ms"], 1100)
        self.assertIsNone(r["cues"][0]["speaker"])
        self.assertEqual(self.get("/transcripts/" + tid, self.b).status_code, 404)
        self.assertEqual(
            self.get("/transcripts/" + tid + "/export?format=srt", self.b).status_code,
            404,
        )
        srt = self.get("/transcripts/" + tid + "/export?format=srt")
        self.assertEqual(srt.status_code, 200, srt.text)
        self.assertIn("00:00:00,200 --> 00:00:01,100", srt.text)
        self.assertTrue(
            self.get("/transcripts/" + tid + "/export?format=vtt").text.startswith(
                "WEBVTT"
            )
        )
        self.assertEqual(
            self.get("/transcripts/" + tid + "/export?format=txt").text, "First word\n"
        )
        data = self.get("/transcripts/" + tid + "/export?format=json").json()
        self.assertEqual(data["source_asset"], aid)
        edit = self.patch(
            t,
            text="Corrected text",
            cues=[
                {
                    "text": "Corrected text",
                    "start_ms": 200,
                    "end_ms": 1200,
                    "speaker": None,
                }
            ],
        )
        self.assertEqual(edit.status_code, 200, edit.text)
        t2 = edit.json()
        self.assertEqual(t2["revision"]["kind"], "human_corrected")
        self.assertEqual(t2["revision"]["cues"][0]["provenance"], "manual")
        self.assertEqual(t2["revision"]["words"], [])
        self.assertEqual(
            self.get("/transcripts/" + tid + "?version=1").json()["revision"]["text"],
            "First word",
        )
        self.assertEqual(self.patch(t, text="Stale edit").status_code, 409)
        trans = self.patch(
            t2,
            kind="translated",
            language="en",
            text="Translated text",
            cues=[
                {
                    "text": "Translated text",
                    "start_ms": 200,
                    "end_ms": 1200,
                    "speaker": None,
                }
            ],
        )
        self.assertEqual(trans.status_code, 200, trans.text)
        rendition = self.post(
            "/transcripts/" + tid + "/renditions",
            {"expected_version": 3, "source_version": 3, "format": "srt"},
        )
        self.assertEqual(rendition.status_code, 201, rendition.text)
        self.assertEqual(rendition.json()["revision"]["kind"], "subtitle_rendition")
        self.assertTrue(self.get("/transcripts?q=Translated").json()["items"])
        delete = self.a.delete(
            "/api/v1/audio/" + aid + "?confirm=true", headers=self.headers
        )
        self.assertEqual(delete.status_code, 409)
        self.assertEqual(len(self.calls), 1)

    def test_long_chunks_offsets_restart_and_actual_gaps(self):
        aid = self.upload(61)
        p = self.post(
            "/transcription/plan",
            {"asset_id": aid, "language": "hi-IN", "timestamp_granularity": "segment"},
        )
        self.assertEqual(p.status_code, 200, p.text)
        self.assertEqual(p.json()["requests"], 3)
        self.assertEqual(p.json()["parts"][-1], {"start_ms": 60000, "end_ms": 61000})
        g = self.submit(aid, language="hi-IN", timestamp_granularity="segment")
        reopened = Database(self.settings.database)

        def handler(req):
            with reopened.connect() as c:
                position = c.execute(
                    "SELECT p.ordinal FROM transcription_parts p JOIN shared_jobs j ON j.id=p.job WHERE p.request=? AND j.status='running'",
                    (g["id"],),
                ).fetchone()[0]
            text = f"Chunk {position + 1}"
            return httpx.Response(
                200,
                json={
                    "transcript": text,
                    "segments": [{"text": text, "start": 0.1, "end": 0.5}],
                },
            )

        for i in range(3):
            self.assertTrue(self.execute(handler=handler, db=reopened))
        t = self.open_transcript(g["id"])
        self.assertEqual(
            [p["start_ms"] for p in t["revision"]["cues"]], [100, 30100, 60100]
        )
        self.assertEqual(t["revision"]["text"], "Chunk 1\nChunk 2\nChunk 3")
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(
            self.submit(
                aid,
                "stt-request-key",
                language="hi-IN",
                timestamp_granularity="segment",
            )["id"],
            g["id"],
        )

    def test_missing_timing_no_fabrication_manual_subtitle(self):
        aid = self.upload()
        g = self.submit(aid)
        self.execute({"transcript": "Untimed recording."})
        t = self.open_transcript(g["id"])
        tid = t["id"]
        self.assertIsNone(t["revision"]["cues"][0]["start_ms"])
        self.assertIsNone(t["revision"]["language"])
        self.assertEqual(
            self.get("/transcripts/" + tid + "/export?format=srt").status_code, 422
        )
        self.assertEqual(
            self.get("/transcripts/" + tid + "/export?format=txt").text,
            "Untimed recording.\n",
        )
        invalid = self.patch(
            t, cues=[{"text": "x", "start_ms": 0, "end_ms": 3000, "speaker": None}]
        )
        self.assertEqual(invalid.status_code, 422)
        good = self.patch(
            t,
            cues=[
                {
                    "text": "Untimed recording.",
                    "start_ms": 40,
                    "end_ms": 1700,
                    "speaker": None,
                }
            ],
        )
        self.assertEqual(good.status_code, 200, good.text)
        self.assertIn(
            "00:00:00,040 --> 00:00:01,700",
            self.get("/transcripts/" + tid + "/export?format=srt").text,
        )

    def test_partial_failure_retry_reuses_success_and_unknown_blocks(self):
        aid = self.upload(31)
        g = self.submit(aid, timestamp_granularity="segment")
        self.execute(
            {
                "transcript": "Successful part",
                "segments": [{"text": "Successful part", "start": 0, "end": 0.8}],
            }
        )
        self.execute({"error": "fixture rejection"}, status=400)
        self.reconcile()
        j = self.detail(g["id"])
        self.assertEqual(j["status"], "partial_failure")
        self.assertIsNone(j["transcript_id"])
        self.assertTrue(any(p.get("text") == "Successful part" for p in j["parts"]))
        retry = self.post(
            "/transcription/jobs/" + g["id"] + "/retry-failed",
            {
                "idempotency_key": "retry-parts-key",
                "permits_provider_processing": True,
                "confirms_free_credits_and_no_billing": True,
            },
        )
        self.assertEqual(retry.status_code, 202, retry.text)
        self.assertEqual(retry.json()["completed_parts"], 1)
        self.execute(
            {
                "transcript": "Retried part",
                "segments": [{"text": "Retried part", "start": 0, "end": 0.5}],
            }
        )
        self.open_transcript(retry.json()["id"])
        self.assertEqual(len(self.calls), 3)
        # A separate recording and malformed provider timing is an uncertain
        # provider outcome, not a successful result or replayable rejection.
        aid2 = self.upload(3)
        bad = self.submit(aid2, "bad-timing-key")
        self.execute(
            {"transcript": "Text", "words": [{"text": "Text", "start": 0, "end": 10}]}
        )
        self.reconcile()
        j = self.detail(bad["id"])
        self.assertEqual(j["status"], "failed")
        self.assertTrue(j["parts"][0]["job"]["outcome_unknown"])
        self.assertIsNone(j["transcript_id"])
        self.assertEqual(self.submit(aid2, "another-key")["id"], bad["id"])

    def test_local_storage_retry_and_corruption_detection(self):
        from fastapi import HTTPException

        aid = self.upload()
        g = self.submit(aid)
        self.execute()
        with patch(
            "shruti_backend.transcription.materialize.save_version",
            side_effect=HTTPException(409, "fixture storage error"),
        ):
            self.reconcile()
        failed = self.detail(g["id"])
        self.assertEqual(failed["status"], "partial_failure")
        self.assertEqual(failed["parts"][0]["job"]["status"], "completed")
        self.assertEqual(
            self.post(
                "/transcription/jobs/" + g["id"] + "/retry-storage", {}
            ).status_code,
            200,
        )
        t = self.open_transcript(g["id"])
        self.assertEqual(len(self.calls), 1)
        with self.db.connect(write=True) as c:
            c.execute(
                "UPDATE transcript_cues SET text='tampered' WHERE version_id=?",
                (t["revision"]["id"],),
            )
        self.assertEqual(self.get("/transcripts/" + t["id"]).status_code, 409)

    def test_nullable_words_and_overlapping_manual_cues(self):
        aid = self.upload()
        g = self.submit(aid)
        self.execute(
            {
                "transcript": "Unaligned first second",
                "words": [
                    {"text": "Unaligned", "start": None, "end": None},
                    {"text": "first", "start": 0.1, "end": 0.8},
                    {"text": "second", "start": 0.7, "end": 1.4},
                ],
            }
        )
        t = self.open_transcript(g["id"])
        self.assertIsNone(t["revision"]["words"][0]["start_ms"])
        self.assertEqual(
            self.get("/transcripts/" + t["id"] + "/export?format=vtt").status_code, 422
        )
        edited = self.patch(
            t,
            cues=[
                {"text": "First", "start_ms": 100, "end_ms": 1000, "speaker": None},
                {"text": "Second", "start_ms": 900, "end_ms": 1400, "speaker": None},
            ],
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(
            self.get("/transcripts/" + t["id"] + "/export?format=srt").status_code, 422
        )

    def test_budget_and_unsupported_modes_are_atomic(self):
        aid = self.upload(31)
        with patch.object(
            self.a.app.state, "settings", replace(self.settings, foundation_call_cap=1)
        ):
            r = self.post("/transcription/jobs", self.body(aid))
            self.assertEqual(r.status_code, 429, r.text)
        with self.db.connect() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM transcription_requests").fetchone()[0],
                0,
            )
            self.assertEqual(
                c.execute("SELECT count(*) FROM shared_jobs").fetchone()[0], 0
            )
        self.assertEqual(
            self.post(
                "/transcription/jobs", self.body(aid, mode="translate")
            ).status_code,
            422,
        )
        self.assertEqual(
            self.post(
                "/transcription/jobs", self.body(aid, diarization=True)
            ).status_code,
            422,
        )
        self.assertEqual(
            self.post("/transcription/jobs", self.body(aid, batch=True)).status_code,
            422,
        )
        self.assertEqual(
            self.post("/transcription/jobs", self.body(aid), self.b).status_code, 404
        )

    def test_batch_diarization_exact_host_and_no_credential_forward(self):
        settings = replace(
            self.settings,
            asr_batch_storage_host="fixtureblob.blob.core.windows.net",
            asr_batch_free_credits=True,
        )
        aid = self.upload()
        with patch.object(self.a.app.state, "settings", settings):
            job = self.submit(aid, batch=True, diarization=True, num_speakers=2)
        remote = "job_fixture_123"
        root = "/speech-to-text/job/v1"
        expected_name = None
        storage_calls = []

        def handler(req):
            nonlocal expected_name
            path = req.url.path
            common = {"job_id": remote, "storage_container_type": "Azure_V1"}
            if path == root:
                body = json.loads(req.content)["job_parameters"]
                self.assertTrue(body["with_diarization"])
                self.assertEqual(body["num_speakers"], 2)
                return httpx.Response(202, json={**common, "job_state": "Accepted"})
            if path == root + "/upload-files":
                expected_name = json.loads(req.content)["files"][0]
                return httpx.Response(
                    200,
                    json={
                        **common,
                        "upload_urls": {
                            expected_name: {
                                "file_url": "https://fixtureblob.blob.core.windows.net/private/"
                                + expected_name
                                + "?sig=fixture"
                            }
                        },
                    },
                )
            if path.endswith("/start"):
                return httpx.Response(200, json={**common, "job_state": "Running"})
            if path.endswith("/status"):
                return httpx.Response(
                    200,
                    json={
                        **common,
                        "job_state": "Completed",
                        "total_files": 1,
                        "successful_files_count": 1,
                        "failed_files_count": 0,
                        "job_details": [
                            {
                                "state": "Success",
                                "inputs": [{"file_name": expected_name}],
                                "outputs": [{"file_name": "0.json"}],
                            }
                        ],
                    },
                )
            if path.endswith("/download-files"):
                return httpx.Response(
                    200,
                    json={
                        **common,
                        "job_state": "Completed",
                        "download_urls": {
                            "0.json": {
                                "file_url": "https://fixtureblob.blob.core.windows.net/private/0.json?sig=fixture"
                            }
                        },
                    },
                )
            self.fail("Unexpected endpoint")

        def storage(req):
            storage_calls.append(req.method)
            self.assertEqual(req.url.host, "fixtureblob.blob.core.windows.net")
            self.assertNotIn("api-subscription-key", req.headers)
            if req.method == "PUT":
                self.assertTrue(req.content.startswith(b"RIFF"))
                return httpx.Response(201)
            return httpx.Response(
                200,
                json={
                    "transcript": "First second",
                    "language_code": "hi-IN",
                    "words": [
                        {"text": "First", "start": 0.1, "end": 0.5},
                        {"text": "second", "start": 0.8, "end": 1.3},
                    ],
                    "diarized_transcript": {
                        "entries": [
                            {
                                "transcript": "First",
                                "start_time_seconds": 0.1,
                                "end_time_seconds": 0.5,
                                "speaker_id": "0",
                            },
                            {
                                "transcript": "second",
                                "start_time_seconds": 0.8,
                                "end_time_seconds": 1.3,
                                "speaker_id": "1",
                            },
                        ]
                    },
                },
            )

        self.assertTrue(
            self.execute(settings=settings, handler=handler, storage=storage)
        )
        t = self.open_transcript(job["id"])
        self.assertEqual([p["speaker"] for p in t["revision"]["cues"]], ["0", "1"])
        self.assertEqual(storage_calls, ["PUT", "GET"])
        self.assertNotIn("sig=fixture", json.dumps(t))
        from shruti_backend.provider import ProviderError
        from shruti_backend.transcription.batch import signed_url

        for u in (
            "http://fixtureblob.blob.core.windows.net/private/a.wav?sig=x",
            "https://evil.example/a.wav?sig=x",
            "https://fixtureblob.blob.core.windows.net.evil.example/a.wav?sig=x",
            "https://fixtureblob.blob.core.windows.net/private/b.wav?sig=x",
        ):
            with self.assertRaises(ProviderError):
                signed_url(settings, u, "a.wav")


if __name__ == "__main__":
    unittest.main()
