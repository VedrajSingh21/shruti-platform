"""Debugger integration tests: synthetic tone fixtures and mocked provider/listener verdicts."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from shruti_backend.config import Settings
from shruti_backend.db import digest, dumps
from shruti_backend.main import create_app
from shruti_backend.provider import ProviderResult
from test_platform import tone


class DebuggerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(tmp.name) / "fixture.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            live_enabled=True,
            live_owner="local:owner@example.invalid",
            tts_cap=8,
            asr_cap=8,
        )
        self.app = create_app(self.settings)
        self.owner = TestClient(self.app, base_url=self.settings.origin)
        self.owner.__enter__()
        self.addCleanup(self.owner.__exit__, None, None, None)
        self.reviewer = TestClient(self.app, base_url=self.settings.origin)
        self.reviewer.__enter__()
        self.addCleanup(self.reviewer.__exit__, None, None, None)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        for client, name in ((self.owner, "Owner"), (self.reviewer, "Listener")):
            response = self.post(
                client,
                "/auth/register",
                {
                    "email": name.lower() + "@example.invalid",
                    "name": name,
                    "password": "fictional-password",
                    "accepted": True,
                },
            )
            self.assertEqual(response.status_code, 200, response.text)
        self.draft = self.post(
            self.owner,
            "/tts/generate",
            {
                "case_id": "ISR-01",
                "baseline": "आपकी किस्त ₹1,05,000 है।",
                "variant": "आपकी किस्त एक लाख पाँच हज़ार रुपये है।",
            },
        ).json()
        self.eid = self.draft["id"]
        self.path = "/debugger/cases/" + self.eid
        self.service = MagicMock()
        self.meta = ProviderResult(
            "fixture-receipt", 7, ["private fixture warning"], None
        )
        self.service.synthesize.side_effect = [
            (tone(180), self.meta),
            (tone(230), self.meta),
        ]
        self.service.transcribe.side_effect = [
            ("आपकी किस्त पचास रुपये है।", self.meta),
            ("आपकी किस्त एक लाख पाँच हज़ार रुपये है।", self.meta),
        ]
        patcher = patch.dict(
            "os.environ",
            {
                "SARVAM_API_KEY": "private-fixture-key",
                "SARVAM_TTS_MODEL": "private-fixture-model",
                "SARVAM_TTS_VOICE": "private-fixture-voice",
            },
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        provider = patch("shruti_backend.live.Sarvam", return_value=self.service)
        provider.start()
        self.addCleanup(provider.stop)

    def post(self, client, path, body):
        return client.post("/api/v1" + path, headers=self.headers, json=body)

    def get(self, client, path):
        return client.get("/api/v1" + path)

    def execute(self, draft):
        return self.post(
            self.owner,
            "/tts/execute",
            {
                "experiment_id": draft["id"],
                "exact_checksum": draft["checksum"],
                "independent_reviewer": "Independent fixture",
                "independent_review_confirmed": True,
                "free_credit_confirmed": True,
                "fictional_only": True,
            },
        )

    def review(self):
        invite = self.post(
            self.owner,
            "/research/pairs/" + self.eid + "/invite",
            {"rights_to_share": True, "independent_listening": True},
        )
        self.assertEqual(invite.status_code, 200, invite.text)
        claimed = self.post(
            self.reviewer,
            "/research/listening/claim",
            {"code": invite.json()["invitation_code"]},
        )
        iid = claimed.json()["review_id"]
        base = "/research/listening/" + iid
        trials = self.get(self.reviewer, base).json()["trials"]
        for trial in trials:
            path = base + "/" + trial["id"]
            self.assertEqual(self.get(self.reviewer, path + "/wav").status_code, 200)
            self.assertEqual(
                self.post(
                    self.reviewer,
                    path + "/heard",
                    {
                        "heard": "Synthetic fixture observation, not actual speech",
                        "listened": True,
                    },
                ).status_code,
                200,
            )
        for trial in self.get(self.reviewer, base).json()["trials"]:
            judgment = (
                "human_verified_pass"
                if trial["role"] == "baseline"
                else "human_confirmed_speech_failure"
            )
            self.assertEqual(
                self.post(
                    self.reviewer,
                    base + "/" + trial["id"] + "/judgment",
                    {"judgment": judgment, "independent": True},
                ).status_code,
                200,
            )

    def case(self):
        response = self.get(self.owner, self.path)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_draft_export_scope_and_no_provider_calls(self):
        case = self.case()
        self.assertEqual(case["recommended_next_step"], "review_exact_draft")
        self.assertIsNone(case["pair"]["eligible_matched_outcome"])
        self.assertIsNone(case["candidate_workaround"])
        self.assertEqual(case["reproduction"]["representation"], "number_words")
        self.assertTrue(case["reproduction"]["text_delta"])
        self.assertEqual(case["provider_calls"], 0)
        self.assertEqual(self.service.synthesize.call_count, 0)
        self.assertEqual(self.get(self.reviewer, self.path).status_code, 404)
        self.assertEqual(
            self.get(self.reviewer, self.path + "/export").status_code, 404
        )
        export = self.get(self.owner, self.path + "/export")
        self.assertEqual(export.status_code, 200)
        self.assertEqual(
            export.json()["payload_sha256"], digest(dumps(export.json()["payload"]))
        )
        self.assertIn("attachment", export.headers["content-disposition"])
        ordinary = self.get(self.owner, "/experiments/" + self.eid).json()
        self.assertEqual(ordinary["debugger"], case)

    def test_listener_and_checker_disagreement_and_corrupted_evidence(self):
        r = self.execute(self.draft)
        self.assertEqual(r.status_code, 202, r.text)
        raw = self.case()
        self.assertEqual(
            raw["pair"]["observations"][0]["classification"], "automated_suspicion_only"
        )
        self.assertIsNone(raw["pair"]["eligible_matched_outcome"])
        self.review()
        decoded = self.case()
        self.assertEqual(decoded["pair"]["eligible_matched_outcome"], "B")
        self.assertEqual(
            [o["classification"] for o in decoded["pair"]["observations"]],
            ["listener_pass_checker_mismatch", "listener_failure_checker_pass"],
        )
        self.assertEqual(
            decoded["candidate_workaround"]["verification"], "one_matched_pair_only"
        )
        self.assertIsNone(decoded["confirmation"]["threshold_reached"])
        for secret in (
            "private-fixture-key",
            "private-fixture-model",
            "private-fixture-voice",
            "private fixture warning",
        ):
            self.assertNotIn(secret, dumps(decoded))
        agent = self.post(self.owner, "/agent/runs", {"goal": "review_evidence"})
        self.assertEqual(agent.status_code, 201)
        self.assertIn("listener_pass_checker_mismatch", dumps(agent.json()))
        repeat = self.post(self.owner, "/research/pairs/" + self.eid + "/repeat", {})
        self.assertEqual(repeat.status_code, 200, repeat.text)
        # Fixture-only DB corruption: preserve the recorded digest, change the actual bytes.
        sid = decoded["pair"]["observations"][0]["run"]["sample_id"]
        with self.app.state.db.connect(write=True) as c:
            c.execute("UPDATE audio SET wav=? WHERE id=?", (tone(400), sid))
        after = self.case()
        self.assertIsNone(after["pair"]["eligible_matched_outcome"])
        self.assertEqual(after["recommended_next_step"], "inspect_audio_integrity")
        self.assertIsNone(after["candidate_workaround"])
        pair_detail = self.get(self.owner, "/research/pairs/" + self.eid).json()
        self.assertEqual(pair_detail["listening"]["matched_outcome"], "unresolved")
        self.assertEqual(pair_detail["listening"]["recorded_matched_outcome"], "B")
        ordinary = self.get(self.owner, "/experiments/" + self.eid).json()
        self.assertEqual(ordinary["research"]["matched_outcome"], "unresolved")
        self.assertEqual(
            self.post(
                self.owner, "/research/pairs/" + self.eid + "/repeat", {}
            ).status_code,
            409,
        )
        self.assertEqual(self.execute(repeat.json()).status_code, 409)
        agent = self.post(self.owner, "/agent/runs", {"goal": "next_experiment"}).json()
        self.assertIn("ineligible for confirmation", dumps(agent["next_actions"]))
        self.assertEqual(self.service.synthesize.call_count, 2)

    def test_identical_audio_with_conflicting_listener_judgments_is_ineligible(self):
        self.service.synthesize.side_effect = [
            (tone(220), self.meta),
            (tone(220), self.meta),
        ]
        r = self.execute(self.draft)
        self.assertEqual(r.status_code, 202, r.text)
        self.review()
        case = self.case()
        self.assertEqual(case["pair"]["recorded_matched_outcome"], "B")
        self.assertIsNone(case["pair"]["eligible_matched_outcome"])
        self.assertTrue(case["pair"]["identical_audio_conflicting_judgments"])
        self.assertEqual(
            case["recommended_next_step"], "reconcile_conflicting_listener_judgments"
        )
        self.assertEqual(
            self.post(
                self.owner, "/research/pairs/" + self.eid + "/repeat", {}
            ).status_code,
            409,
        )
        agent = self.post(self.owner, "/agent/runs", {"goal": "next_experiment"}).json()
        self.assertIn("Identical saved audio", dumps(agent["next_actions"]))
        self.assertEqual(self.service.synthesize.call_count, 2)
