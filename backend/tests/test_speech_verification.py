"""Actual API contracts with disposable PCM + isolated Sarvam HTTP fixtures."""

import base64
import io
import tempfile
import unittest
import wave
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from shruti_backend.config import Settings
from shruti_backend.foundation import jobs
from shruti_backend.foundation.providers import SarvamAdapter
from shruti_backend.main import create_app
from shruti_backend.speech_verification.normalization import canonical, screen
from shruti_backend.studio.materialize import reconcile_one as studio_reconcile
from shruti_backend.transcription.materialize import (
    reconcile_one as transcript_reconcile,
)


def pcm(value=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(value.to_bytes(2, "little", signed=True) * 16000)
    return out.getvalue()


class NormalizationTest(unittest.TestCase):
    def test_numeric_context_and_unit(self):
        script = "Budget is ₹1,05,000 and attendance is 50 people."
        claim = {
            "key": "budget",
            "kind": "currency",
            "value": "105000",
            "binding": "₹1,05,000",
            "excerpt": "₹1,05,000",
        }
        self.assertEqual(
            screen(
                script,
                claim,
                "Budget is one lakh five thousand rupees and attendance is 50 people.",
            )["status"],
            "screening_passed",
        )
        self.assertEqual(
            screen(
                script,
                claim,
                "Budget is 1.05 lakh dollars and attendance is 50 people.",
            )["status"],
            "potential_discrepancy",
        )
        self.assertEqual(
            screen(
                script, claim, "Budget is ₹1,05,001 and attendance is ₹1,05,000 people."
            )["status"],
            "potential_discrepancy",
        )
        self.assertEqual(
            screen(script, claim, "Different reporting ₹1,05,000 number.")["status"],
            "transcription_uncertainty",
        )
        self.assertEqual(canonical("एक लाख पाँच हजार", "number")[0], 105000)
        self.assertEqual(canonical("₹१.०५ लाख", "currency")[0], 105000)
        self.assertEqual(str(canonical("₹50.01", "currency")[0]), "50.01")
        self.assertEqual(canonical("₹50.01", "currency")[1], "INR")

    def test_identifier_time_date_uncertainty(self):
        claim = {
            "key": "id",
            "kind": "identifier",
            "value": "00150",
            "binding": "00150",
        }
        self.assertEqual(
            screen("Code 00150 is active.", claim, "Code 150 is active.")["status"],
            "potential_discrepancy",
        )
        self.assertEqual(canonical("zero zero one five zero", "identifier")[0], "00150")
        self.assertIsNone(canonical("04/03/2027", "date")[0])
        self.assertEqual(canonical("04/03/2027", "date", "dmy")[0], "2027-03-04")
        self.assertEqual(
            canonical("four March two thousand twenty seven", "date")[0], "2027-03-04"
        )
        self.assertEqual(canonical("five thirty PM", "time")[0], "17:30:00")
        self.assertEqual(canonical("०५:३०", "time")[0], "05:30:00")
        self.assertEqual(canonical("पाँच किलोमीटर", "measurement"), (5, "km"))


class VerificationApiTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(d.name) / "verify.db",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            live_enabled=True,
            live_owner="local:owner@example.invalid",
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=12,
            provider_key="fixture-verify-key",
        )
        for name in ("start", "close"):
            p = patch("shruti_backend.main.SharedWorker." + name)
            p.start()
            self.addCleanup(p.stop)
        self.a = self.client("owner")
        self.b = self.client("listener")
        self.o = self.client("outsider")
        self.db = self.a.app.state.db
        self.calls = []
        self.tts_count = 0
        self.ws = self.post("/workspaces", {"name": "Verification fixture"}, 201)["id"]
        self.consent = {
            "permits_provider_processing": True,
            "confirms_free_credits_and_no_billing": True,
        }

    @property
    def headers(self):
        return {"Origin": self.settings.origin, "X-Shruti-Request": "1"}

    def client(self, label):
        c = TestClient(create_app(self.settings), base_url=self.settings.origin)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        r = c.post(
            "/api/v1/auth/register",
            headers=self.headers,
            json={
                "email": label + "@example.invalid",
                "password": "fixture-test-password",
                "name": label,
                "accepted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def post(self, path, body, status=200, client=None):
        r = (client or self.a).post("/api/v1" + path, headers=self.headers, json=body)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def get(self, path, status=200, client=None):
        r = (client or self.a).get("/api/v1" + path)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def process(self, spoken="Budget is ₹100.50 today."):
        def handle(r):
            self.calls.append(r.url.path)
            if r.url.path == "/text-to-speech":
                self.tts_count += 1
                return httpx.Response(
                    200,
                    json={"audios": [base64.b64encode(pcm(self.tts_count)).decode()]},
                )
            if r.url.path == "/speech-to-text":
                return httpx.Response(
                    200, json={"transcript": spoken, "language_code": "en-IN"}
                )
            self.fail("Unexpected external provider request.")

        while jobs.process_one(
            self.db,
            self.settings,
            lambda settings: SarvamAdapter(
                settings, httpx.MockTransport(handle), sleep=lambda _: None
            ),
        ):
            pass
        for fn in (studio_reconcile, transcript_reconcile):
            for _ in range(100):
                if not fn(self.db, self.settings):
                    break
            else:
                self.fail("Local worker did not settle.")

    def make_generation(self, sentence):
        script = self.post(
            "/studio/scripts",
            {
                "workspace_id": self.ws,
                "title": "Fixture narration",
                "model": "bulbul:v3",
                "segments": [{"text": sentence, "language": "en-IN", "voice": "shubh"}],
            },
            201,
        )
        g = self.post(
            "/studio/generate",
            {
                "script_id": script["id"],
                "version": 1,
                "idempotency_key": "studio-fixture",
                "positions": [0],
                **self.consent,
            },
            202,
        )
        self.process()
        g = self.get("/studio/generations/" + g["id"])
        return g

    def verify(self, g, extra, spoken):
        body = {"generation_id": g["id"], "asset_id": g["assembled_asset"], **extra}
        p = self.post("/verification/plan", body)
        self.assertEqual(p["plan"]["requests"], 1)
        r = self.post(
            "/verification/run",
            {
                **body,
                "plan_checksum": p["checksum"],
                "idempotency_key": "verify-fixture-001",
                "confirms_exact_script_and_claims": True,
                **self.consent,
            },
            202,
        )
        self.assertEqual(r["request_status"], "processing")
        self.process(spoken)
        return self.post("/verification/" + r["id"] + "/materialize", {})

    def test_contextual_api_independent_review_correction(self):
        sentence = "Budget is ₹100.50 today."
        g = self.make_generation(sentence)
        r = self.verify(
            g,
            {
                "claims": [
                    {
                        "key": "budget",
                        "kind": "currency",
                        "value": "100.50",
                        "binding": "₹100.50",
                    }
                ]
            },
            "Budget is ₹100.05 today.",
        )
        fid = r["findings"][0]["id"]
        self.assertEqual(r["findings"][0]["status"], "potential_discrepancy")
        self.assertEqual(r["status"], "potential_discrepancy")
        self.get("/verification/" + r["id"], 404, self.o)
        invite = self.post(
            "/verification/" + r["id"] + "/invite",
            {"confirms_private_evidence_sharing": True},
            201,
        )
        self.post(
            "/verification/invites/claim", {"code": invite["code"]}, client=self.b
        )
        self.get("/verification/" + r["id"], client=self.b)
        self.assertEqual(
            self.b.get("/api/v1/audio/" + g["assembled_asset"] + "/stream").status_code,
            404,
        )
        self.assertEqual(
            self.b.get(
                "/api/v1/verification/" + r["id"] + "/audio",
                headers={"Range": "bytes=0-43"},
            ).status_code,
            206,
        )
        review = {
            "finding_checksum": r["findings"][0]["checksum"],
            "audio_checksum": r["input"]["audio_checksum"],
            "transcript_checksum": r["transcript"]["checksum"],
            "decision": "confirmed_speech_error",
            "note": "Fixture only; isolated mock.",
            "listened_to_actual_audio": True,
            "independent_listener": True,
        }
        verdict = self.post(
            "/verification/findings/" + fid + "/review", review, client=self.b
        )
        self.assertEqual(
            verdict["findings"][0]["status"], "human_confirmed_speech_error"
        )
        path = "/verification/findings/" + fid
        c = self.post(
            path + "/suggest-correction",
            {"note": "Fixture settings adjustment only.", "pace": 0.9},
            201,
        )
        self.assertFalse(c["approved"])
        c = self.post(
            path + "/apply-correction",
            {
                "correction_id": c["id"],
                "correction_checksum": c["checksum"],
                "confirms_same_meaning_and_claims": True,
            },
        )
        self.assertTrue(c["approved"])
        c = self.post(
            path + "/regenerate",
            {
                "correction_id": c["id"],
                "correction_checksum": c["checksum"],
                "idempotency_key": "regen-fixture",
                "confirms_same_meaning_and_claims": True,
                **self.consent,
            },
            202,
        )
        self.process()
        plan = self.post(
            path + "/retest",
            {"correction_id": c["id"], "idempotency_key": "retest-fixture"},
        )
        self.assertEqual(plan["plan"]["requests"], 1)
        child = self.post(
            path + "/retest",
            {
                "correction_id": c["id"],
                "idempotency_key": "retest-fixture",
                "plan_checksum": plan["checksum"],
                **self.consent,
            },
        )
        self.process("Budget is ₹100.50 today.")
        child = self.post("/verification/" + child["id"] + "/materialize", {})
        self.assertEqual(child["findings"][0]["status"], "screening_passed")
        self.assertNotEqual(child["status"], "correction_verified")
        child_invite = self.post(
            "/verification/" + child["id"] + "/invite",
            {"confirms_private_evidence_sharing": True},
            201,
        )
        self.post(
            "/verification/invites/claim", {"code": child_invite["code"]}, client=self.b
        )
        self.assertEqual(
            self.b.get(
                "/api/v1/verification/" + child["id"] + "/audio",
                headers={"Range": "bytes=0-43"},
            ).status_code,
            206,
        )
        checked = self.post(
            "/verification/findings/" + child["findings"][0]["id"] + "/review",
            {
                "finding_checksum": child["findings"][0]["checksum"],
                "audio_checksum": child["input"]["audio_checksum"],
                "transcript_checksum": child["transcript"]["checksum"],
                "decision": "dismissed_discrepancy",
                "note": "Fixture retest matching observation.",
                "listened_to_actual_audio": True,
                "independent_listener": True,
            },
            client=self.b,
        )
        self.assertEqual(checked["findings"][0]["status"], "screening_passed")
        self.assertTrue(checked["findings"][0]["independent_match"])
        self.assertEqual(checked["status"], "correction_verified")
        self.assertEqual(child["parent"], r["id"])
        report = self.get("/verification/" + r["id"] + "/report")
        self.assertEqual(len(report["correction_retest_runs"]), 1)
        self.assertEqual(
            self.calls,
            [
                "/text-to-speech",
                "/speech-to-text",
                "/text-to-speech",
                "/speech-to-text",
            ],
        )
        self.post(
            "/verification/" + r["id"] + "/invites/" + invite["id"] + "/revoke",
            {"confirm": True},
        )
        self.assertEqual(
            self.b.get("/api/v1/verification/" + r["id"] + "/audio").status_code, 404
        )

    def test_processed_derivative_refinement_provenance(self):
        g = self.make_generation("Budget is ₹100.50 today.")
        edited = self.post(
            "/audio/edit",
            {
                "asset_id": g["assembled_asset"],
                "operation": "gain",
                "parameter": 6,
                "confirm_rights": True,
                "disclose_edit": True,
            },
            201,
        )["outputs"][0]
        p = self.post(
            "/verification/plan",
            {
                "generation_id": g["id"],
                "asset_id": edited["id"],
                "claims": [
                    {
                        "key": "budget",
                        "kind": "currency",
                        "value": "100.50",
                        "binding": "₹100.50",
                    }
                ],
            },
        )
        provenance = p["plan"]["audio_provenance"]
        self.assertEqual(provenance["kind"], "processed_derivative")
        self.assertEqual(provenance["original_generated_asset"], g["assembled_asset"])
        self.assertEqual(provenance["edits"][0]["outputs"][0]["asset"], edited["id"])
        self.assertEqual(self.calls, ["/text-to-speech"])

    def test_newsroom_approval_and_source_edit_stale(self):
        sentence = "Budget is ₹100.50 today."
        seg = {
            "key": "main",
            "text": sentence,
            "claims": [
                {
                    "key": "budget",
                    "kind": "currency",
                    "value": "100.50",
                    "excerpt": "₹100.50",
                }
            ],
        }
        story = self.post(
            "/newsroom/stories",
            {
                "title": "Fixture",
                "source_language": "en-IN",
                "target_languages": ["en-IN"],
                "rights_confirmed": True,
                "segments": [seg],
            },
            201,
        )
        root = "/newsroom/stories/" + story["id"]
        source = story["source"]
        self.post(
            root + "/sources/approve",
            {
                "version": 1,
                "checksum": source["checksum"],
                "confirms_approved_source_and_claims": True,
            },
        )
        v = self.post(
            root + "/variants",
            {
                "source_version": 1,
                "segment_key": "main",
                "language": "en-IN",
                "expected_previous_version": 0,
                "text": sentence,
                "bindings": {"budget": "₹100.50"},
            },
            201,
        )
        g = self.make_generation(sentence)
        self.post(
            "/verification/plan",
            {
                "generation_id": g["id"],
                "asset_id": g["assembled_asset"],
                "story_id": story["id"],
                "variant_id": v["id"],
            },
            409,
        )
        self.post(
            root + "/variants/" + v["id"] + "/approve",
            {
                "checksum": v["checksum"],
                "confirms_translation_and_claim_fidelity": True,
            },
        )
        r = self.verify(g, {"story_id": story["id"], "variant_id": v["id"]}, sentence)
        self.assertEqual(r["findings"][0]["status"], "screening_passed")
        self.post(
            root + "/sources",
            {
                "title": "Fixture amended",
                "segments": [
                    {
                        **seg,
                        "text": "Budget is ₹100.51 today.",
                        "claims": [
                            {
                                "key": "budget",
                                "kind": "currency",
                                "value": "100.51",
                                "excerpt": "₹100.51",
                            }
                        ],
                    }
                ],
                "expected_version": 1,
                "rights_confirmed": True,
                "reason": "Fixture correction",
            },
            201,
        )
        self.assertEqual(self.get("/verification/" + r["id"])["status"], "stale")


if __name__ == "__main__":
    unittest.main()
