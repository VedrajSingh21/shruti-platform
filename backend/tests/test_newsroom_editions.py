"""Multilingual production: real adapter request shape, isolated HTTP fixtures only."""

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
from shruti_backend.foundation import jobs
from shruti_backend.foundation.providers import SarvamAdapter
from shruti_backend.main import create_app
from shruti_backend.newsroom.verification import edition_transcript_screen
from shruti_backend.studio.materialize import reconcile_one as studio_reconcile
from shruti_backend.transcription.materialize import (
    reconcile_one as transcript_reconcile,
)


def wav():
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        w.writeframes(b"\x01\x00" * 16000)
    return out.getvalue()


class EditionTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(d.name) / "editions.db",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            live_enabled=True,
            live_owner="local:editor@example.invalid",
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=20,
            provider_key="fixture-edition-test",
        )
        for name in ("start", "close"):
            p = patch("shruti_backend.main.SharedWorker." + name)
            p.start()
            self.addCleanup(p.stop)
        self.a = self.client("editor")
        self.b = self.client("outsider")
        self.db = self.a.app.state.db
        self.calls = []
        self.payload = {
            "title": "Authorized article",
            "source_language": "en-IN",
            "target_languages": ["hi-IN", "en-IN", "mr-IN"],
            "rights_confirmed": True,
            "segments": [
                {
                    "key": "main",
                    "text": "The fictional council will buy 150 buses.",
                    "claims": [
                        {
                            "key": "bus-count",
                            "kind": "number",
                            "value": "150",
                            "excerpt": "150",
                        }
                    ],
                }
            ],
        }
        self.story = self.post("/stories", self.payload, 201)
        self.source = self.post(
            "/stories/" + self.story["id"] + "/sources/approve",
            {
                "version": 1,
                "checksum": self.story["source"]["checksum"],
                "confirms_approved_source_and_claims": True,
            },
        )
        self.base = "/stories/" + self.story["id"]
        self.consent = {
            "idempotency_key": "translation-fixture",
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
                "password": "fixture-password-example",
                "name": label,
                "accepted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def post(self, path, payload, status=200, client=None):
        r = (client or self.a).post(
            "/api/v1/newsroom" + path, headers=self.headers, json=payload
        )
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def get(self, path, status=200, client=None):
        r = (client or self.a).get("/api/v1/newsroom" + path)
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def independent_review(self, eid, g, ver):
        path = "/editions/" + eid
        body = {
            "generation_id": g["id"], "verification_id": ver["id"],
            "audio_checksum": g["audio_checksum"], "transcript_checksum": ver["transcript_checksum"],
            "decision": "approved", "confirms_listened_to_exact_audio": True,
            "confirms_claim_and_pronunciation_review": True,
            "note": "Isolated software fixture approval; not real listening evidence.",
        }
        self.post(path + "/listen-review", body, 403)
        url = "/api/v1/newsroom" + path + "/generations/" + g["id"] + "/review-audio"
        self.assertEqual(self.b.get(url).status_code, 404)
        reviewer = self.client("independent-reviewer")
        invite = self.post(self.base + "/invites", {"role":"reviewer","confirms_private_story_access":True}, 201)
        self.post("/invites/claim", {"code":invite["code"]}, client=reviewer)
        self.post(path + "/listen-review", body, 409, client=reviewer)
        self.assertEqual(reviewer.get("/api/v1/audio/" + g["assembled_asset"] + "/download").status_code, 404)
        self.assertEqual(reviewer.get(url, headers={"Range":"bytes=999999999-"}).status_code, 416)
        self.post(path + "/listen-review", body, 409, client=reviewer)
        self.assertEqual(self.get(path, client=reviewer)["generations"][0]["id"], g["id"])
        recording = reviewer.get(url)
        self.assertEqual(recording.status_code, 200)
        self.assertTrue(recording.content.startswith(b"RIFF"))
        self.post(path + "/listen-review", body, client=reviewer)
        return reviewer

    def translation(self, langs=None):
        return {
            "source_version": 1,
            "source_checksum": self.source["checksum"],
            "languages": langs or ["hi-IN", "en-IN"],
            **self.consent,
        }

    def process(self, failed_language=None, risk_content=None):
        def handle(r):
            self.calls.append(r.url.path)
            self.assertEqual(
                r.headers.get("api-subscription-key"), self.settings.provider_key
            )
            if r.url.path == "/translate":
                b = json.loads(r.content)
                if b["target_language_code"] == failed_language:
                    return httpx.Response(400, json={"message": "fixture"})
                return httpx.Response(
                    200,
                    json={
                        "translated_text": "काउंसिल 150 बसें खरीदेगी।",
                        "source_language_code": "en-IN",
                    },
                )
            if r.url.path == "/text-to-speech":
                return httpx.Response(
                    200, json={"audios": [base64.b64encode(wav()).decode()]}
                )
            if r.url.path == "/speech-to-text":
                self.assertIn(b'name="timestamp_granularity"', r.content)
                self.assertIn(b"\r\n\r\nword\r\n", r.content)
                return httpx.Response(
                    200,
                    json={
                        "transcript": "काउंसिल 150 बसें खरीदेगी।",
                        "language_code": "hi-IN",
                    },
                )
            if r.url.path == "/v2/chat/completions":
                self.assertIn(
                    "untrusted text", json.loads(r.content)["messages"][0]["content"]
                )
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "finish_reason": "stop",
                                "message": {"content": json.dumps(risk_content)},
                            }
                        ]
                    },
                )
            self.fail("Unexpected external call")

        while jobs.process_one(
            self.db,
            self.settings,
            lambda s: SarvamAdapter(
                s, httpx.MockTransport(handle), sleep=lambda _: None
            ),
        ):
            pass
        for fn in (studio_reconcile, transcript_reconcile):
            for _ in range(100):
                if not fn(self.db, self.settings):
                    break
            else:
                self.fail("Materialization did not finish")

    def approve(self, e):
        return self.post(
            "/editions/" + e["id"] + "/approve",
            {
                "version": e["revision"]["version"],
                "checksum": e["revision"]["checksum"],
                "confirms_translation_and_claim_fidelity": True,
            },
        )

    def test_contextual_word_numbers_and_correct_role(self):
        claim={"books":{"key":"books","kind":"number","value":"150","excerpt":"150"}}
        script="काल्पनिक शहर के पुस्तकालय ने 150 नई किताबें खरीदीं।"
        good=edition_transcript_screen(script,{"books":"150"},claim,
            "काल्पनिक शहर के पुस्तकालय ने एक सौ पचास नई किताबें खरीदीं।")
        self.assertEqual(good["status"],"screening_passed")
        self.assertEqual(good["results"][0]["observed_normalized"],"150")
        bad=edition_transcript_screen(script,{"books":"150"},claim,
            "काल्पनिक शहर के पुस्तकालय ने एक सौ पचहत्तर नई किताबें खरीदीं। अन्यत्र 150 थे।")
        self.assertNotEqual(bad["status"],"screening_passed")
        self.assertNotEqual(edition_transcript_screen(script,{"books":"150"},claim,
            "अन्यत्र 150 लोग थे।")["status"],"screening_passed")

    def test_complete_edition_flow_and_stale_source(self):
        data = self.translation()
        p = self.post(
            self.base + "/translation-plan",
            {k: v for k, v in data.items() if k not in self.consent},
        )
        self.assertEqual(p["requests"], 1)
        result = self.post(self.base + "/translate", data, 202)["items"]
        self.assertEqual(len(result), 2)
        hi, en = result
        self.assertEqual(en["translation_status"], "draft_saved")
        self.assertEqual(
            self.post(self.base + "/translate", data, 202)["items"][0]["id"], hi["id"]
        )
        self.get("/editions/" + hi["id"], 404, self.b)
        self.process()
        self.assertEqual(self.calls, ["/translate"])
        e = self.post("/editions/" + hi["id"] + "/materialize", {})
        self.assertIsNotNone(e["revision"])
        e = self.approve(e)
        self.assertEqual(len(e["approval"]["variants"]), 1)
        body = {
            "version": e["revision"]["version"],
            "checksum": e["revision"]["checksum"],
            "model": "bulbul:v3",
            "voice": "shubh",
            **self.consent,
            "idempotency_key": "generation-fixture",
        }
        g = self.post("/editions/" + e["id"] + "/generate", body, 202)["generations"][0]
        repeated = self.post("/editions/" + e["id"] + "/generate", body, 202)[
            "generations"
        ][0]
        self.assertEqual(g["id"], repeated["id"])
        self.process()
        e = self.get("/editions/" + e["id"])
        g = e["generations"][0]
        self.assertEqual(g["status"], "completed")
        self.assertTrue(g["assembled_asset"])
        ar = self.a.get(
            "/api/v1/newsroom/editions/"
            + e["id"]
            + "/generations/"
            + g["id"]
            + "/download"
        )
        self.assertEqual(ar.status_code, 200)
        self.assertTrue(ar.content.startswith(b"RIFF"))
        vbody = {
            "generation_id": g["id"],
            **self.consent,
            "idempotency_key": "verify-fixture",
        }
        plan = self.post(
            "/editions/" + e["id"] + "/verification-plan", {"generation_id": g["id"]}
        )
        self.assertEqual(plan["requests"], 1)
        self.assertEqual(plan["timestamp_granularity"], "word")
        self.post("/editions/" + e["id"] + "/verify", vbody, 202)
        self.process()
        e = self.get("/editions/" + e["id"])
        g = e["generations"][0]
        ver = g["verifications"][0]
        self.assertEqual(ver["status"], "completed")
        self.assertIn("150", ver["transcript"])
        reviewer = self.independent_review(e["id"], g, ver)
        self.assertEqual(
            self.calls, ["/translate", "/text-to-speech", "/speech-to-text"]
        )
        changed = {
            **self.payload,
            "segments": [
                {
                    "key": "main",
                    "text": "The fictional council will buy 175 buses.",
                    "claims": [
                        {
                            "key": "bus-count",
                            "kind": "number",
                            "value": "175",
                            "excerpt": "175",
                        }
                    ],
                }
            ],
        }
        changed.pop("source_language")
        changed.pop("target_languages")
        self.post(
            self.base + "/sources",
            {**changed, "expected_version": 1, "reason": "Fixture correction"},
            201,
        )
        self.assertTrue(self.get("/editions/" + e["id"])["stale"])
        self.assertEqual(reviewer.get("/api/v1/newsroom/editions/" + e["id"] + "/generations/" + g["id"] + "/review-audio").status_code, 409)
        self.post(
            "/editions/" + e["id"] + "/generate",
            {**body, "idempotency_key": "stale-generation"},
            409,
        )

    def test_independent_failure_and_manual_claim_validation(self):
        data = self.translation(["hi-IN", "mr-IN"])
        res = self.post(self.base + "/translate", data, 202)["items"]
        self.process(failed_language="mr-IN")
        e = self.post("/editions/" + res[0]["id"] + "/materialize", {})
        self.assertEqual(
            self.get("/editions/" + res[1]["id"])["translation_status"], "failed"
        )
        self.post("/editions/" + res[1]["id"] + "/materialize", {}, 409)
        r = self.a.patch(
            "/api/v1/newsroom/editions/" + e["id"],
            headers=self.headers,
            json={
                "expected_version": e["revision"]["version"],
                "segments": [
                    {
                        "segment_key": "main",
                        "text": "175 बसें",
                        "bindings": {"bus-count": "175"},
                    }
                ],
                "glossary": [],
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        e = r.json()
        self.post(
            "/editions/" + e["id"] + "/approve",
            {
                "version": e["revision"]["version"],
                "checksum": e["revision"]["checksum"],
                "confirms_translation_and_claim_fidelity": True,
            },
            409,
        )
        self.assertEqual(len(self.calls), 2)

    def test_optional_risk_advice_requires_real_excerpts(self):
        e = self.post(self.base + "/translate", self.translation(["en-IN"]), 202)[
            "items"
        ][0]
        body = {
            "version": e["revision"]["version"],
            "checksum": e["revision"]["checksum"],
            "segment_key": "main",
            **self.consent,
            "idempotency_key": "risk-fixture-one",
        }
        self.post("/editions/" + e["id"] + "/risk-draft", body, 202)
        self.process(
            risk_content=[
                {
                    "source_excerpt": "150",
                    "translation_excerpt": "150",
                    "risk": "Review source context.",
                }
            ]
        )
        result = self.get("/editions/" + e["id"] + "/risk-drafts")["items"][0]
        self.assertEqual(result["suggestions"][0]["source_excerpt"], "150")
        self.assertIsNone(self.get("/editions/" + e["id"])["approval"])
        # Different request with same source uses new explicit idempotency key
        # after known successful completion. Fabricated evidence is rejected.
        self.post(
            "/editions/" + e["id"] + "/risk-draft",
            {**body, "idempotency_key": "risk-fixture-two"},
            202,
        )
        self.process(
            risk_content=[
                {
                    "source_excerpt": "999",
                    "translation_excerpt": "150",
                    "risk": "Invented",
                }
            ]
        )
        self.assertIn(
            "result_error",
            self.get("/editions/" + e["id"] + "/risk-drafts")["items"][0],
        )
        self.assertEqual(self.calls, ["/v2/chat/completions", "/v2/chat/completions"])

    def test_budget_and_unsupported_combination(self):
        data = self.translation(["hi-IN", "mr-IN"])
        self.a.app.state.settings = replace(self.settings, foundation_call_cap=1)
        self.post(self.base + "/translate", data, 429)
        self.assertEqual(self.get(self.base + "/editions")["items"], [])
        self.a.app.state.settings = self.settings
        self.assertEqual(len(self.calls), 0)
