"""End-to-end research agent tests; artificial WAVs and isolated SQLite only."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from shruti_backend.config import Settings
from shruti_backend.db import digest, dumps
from shruti_backend.main import create_app
from test_platform import tone


class AgentIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(self.tmp.name) / "agent.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            live_enabled=False,
        )
        self.app = create_app(self.settings)
        self.a = TestClient(self.app, base_url=self.settings.origin)
        self.a.__enter__()
        self.addCleanup(self.a.__exit__, None, None, None)
        self.b = TestClient(self.app, base_url=self.settings.origin)
        self.b.__enter__()
        self.addCleanup(self.b.__exit__, None, None, None)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        for client, name in ((self.a, "Owner"), (self.b, "Other")):
            r = self.post(
                client,
                "/auth/register",
                {
                    "email": name.lower() + "@example.invalid",
                    "name": name,
                    "password": "fixture-password-1234",
                    "accepted": True,
                },
            )
            self.assertEqual(r.status_code, 200, r.text)
        self.addCleanup(self.assert_no_reservations)

    def assert_no_reservations(self):
        with self.app.state.db.connect() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM provider_reservations").fetchone()[0], 0
            )

    def post(self, c, route, body):
        return c.post("/api/v1" + route, json=body, headers=self.headers)

    def agent(self, body, client=None):
        r = self.post(client or self.a, "/agent/runs", body)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def upload(self, freq, did=None):
        form = {"rights_confirmed": "true", "language": "und"}
        if did:
            form["dataset_id"] = did
        r = self.a.post(
            "/api/v1/anatomy/inspect",
            files={"file": ("fixture.wav", tone(freq), "audio/wav")},
            data=form,
            headers=self.headers,
        )
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_empty_workspace_and_safe_goal_routing(self):
        self.assertEqual(self.a.get("/api/v1/agent/tools").status_code, 200)
        anonymous = TestClient(self.app, base_url=self.settings.origin)
        self.assertEqual(
            anonymous.post(
                "/api/v1/agent/runs",
                json={"goal": "workspace_audit"},
                headers=self.headers,
            ).status_code,
            401,
        )
        self.assertEqual(
            self.a.post(
                "/api/v1/agent/runs", json={"goal": "workspace_audit"}
            ).status_code,
            403,
        )
        r = self.agent({"task": "audit my workspace"})
        self.assertEqual(r["status"], "complete")
        self.assertEqual(r["goal"], "workspace_audit")
        self.assertEqual(
            [x["tool"] for x in r["trace"]], ["workspace_inventory", "server_readiness"]
        )
        self.assertEqual(r["trace"][0]["observation"]["counts"]["recordings"], 0)
        self.assertTrue(any(a["target"] == "Voice Anatomy" for a in r["next_actions"]))
        self.assertEqual(r["provider_calls"], 0)
        unknown = self.agent({"task": "delete all audio and publish private data"})
        self.assertEqual(unknown["status"], "needs_input")
        self.assertEqual(unknown["trace"], [])
        ambiguous = self.agent({"task": "validate dataset and compare recordings"})
        self.assertEqual(ambiguous["status"], "needs_input")
        self.assertEqual(ambiguous["trace"], [])
        missing = self.agent({"goal": "inspect_recording"})
        self.assertEqual(missing["status"], "needs_input")
        fetched = self.a.get("/api/v1/agent/runs/" + r["id"]).json()
        self.assertEqual(r["audit_sha256"], fetched["audit_sha256"])
        with self.app.state.db.connect() as c:
            raw = c.execute(
                "SELECT result,result_digest FROM agent_runs WHERE id=?", (r["id"],)
            ).fetchone()
            self.assertEqual(digest(raw["result"]), raw["result_digest"])
        self.assertEqual(self.b.get("/api/v1/agent/runs/" + r["id"]).status_code, 404)
        self.assertEqual(self.b.get("/api/v1/agent/runs").json()["runs"], [])

    def test_actual_recording_model_dataset_and_comparison_tools(self):
        did = self.post(
            self.a,
            "/datasets",
            {
                "name": "Agent calibration signals",
                "language": "und",
                "license": "Original fixtures private",
            },
        ).json()[0]["id"]
        a = self.upload(180, did)
        b = self.upload(240, did)
        dataset = self.agent({"goal": "validate_dataset", "dataset_id": did})
        self.assertEqual(dataset["status"], "complete")
        observation = dataset["trace"][0]["observation"]
        self.assertTrue(observation["integrity_passed"])
        self.assertEqual(observation["checked_recordings"], 2)
        self.assertEqual(
            self.agent({"goal": "inspect_recording"})["status"], "needs_input"
        )
        r = self.agent({"goal": "inspect_recording", "sample_ids": [a["id"]]})
        self.assertEqual(r["status"], "complete", r["summary"])
        self.assertEqual(
            [t["tool"] for t in r["trace"]], ["recording_integrity", "signal_inference"]
        )
        model = r["trace"][1]["observation"]
        self.assertEqual(model["model_id"], "shruti-signal-v1")
        self.assertEqual(model["audio_sha256"], a["checksumSha256"])
        self.assertEqual(model["counts"]["periodic_signal"], model["evaluated_windows"])
        self.assertGreater(model["evaluated_windows"], 0)
        compare = self.agent(
            {"goal": "compare_recordings", "sample_ids": [a["id"], b["id"]]}
        )
        self.assertEqual(compare["status"], "complete", compare["summary"])
        raw = compare["trace"][-1]["observation"]["comparison"]
        pitch = next(x for x in raw["metrics"] if x["key"] == "median_pitch_hz")
        self.assertGreater(pitch["delta"], 50)
        self.assertLess(pitch["delta"], 70)
        capped = self.agent(
            {
                "goal": "compare_recordings",
                "sample_ids": [a["id"], b["id"]],
                "max_steps": 2,
            }
        )
        self.assertEqual(capped["status"], "blocked")
        self.assertEqual(capped["steps_used"], 2)
        series = self.agent(
            {"goal": "measure_variability", "sample_ids": [a["id"], b["id"]]}
        )
        self.assertEqual(series["status"], "complete", series["summary"])
        self.assertEqual(
            series["trace"][0]["observation"]["series"]["recording_count"], 2
        )
        foreign = self.agent(
            {"goal": "inspect_recording", "sample_ids": [a["id"]]}, self.b
        )
        self.assertEqual(foreign["status"], "blocked")
        self.assertNotIn(a["title"], str(foreign))
        with self.app.state.db.connect(write=True) as c:
            c.execute("UPDATE audio SET wav=? WHERE id=?", (tone(350), a["id"]))
        blocked = self.agent({"goal": "inspect_recording", "sample_ids": [a["id"]]})
        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(blocked["trace"][-1]["tool"], "recording_integrity")
        corrupted = self.agent({"goal": "validate_dataset", "dataset_id": did})
        self.assertFalse(corrupted["trace"][0]["observation"]["integrity_passed"])

    def test_checksum_approved_draft_and_adaptive_next_step(self):
        with (
            patch(
                "shruti_backend.live.Sarvam",
                side_effect=AssertionError("No provider calls"),
            ),
            patch(
                "shruti_backend.controls.Sarvam",
                side_effect=AssertionError("No provider calls"),
            ),
        ):
            r = self.agent({"goal": "next_experiment"})
            self.assertEqual(r["status"], "complete", r["summary"])
            self.assertEqual(
                [x["tool"] for x in r["trace"]],
                [
                    "workspace_inventory",
                    "server_readiness",
                    "evidence_ledger",
                    "controlled_variant_search",
                ],
            )
            proposal = r["proposal"]
            self.assertIsNotNone(proposal)
            exact = {"operation": proposal["operation"], "payload": proposal["payload"]}
            self.assertEqual(
                proposal["approval_checksum"], "sha256:" + digest(dumps(exact))
            )
            self.assertEqual(proposal["payload"]["case_id"], "P01")
            self.assertEqual(self.a.get("/api/v1/experiments").json(), [])
            route = "/agent/runs/" + r["id"] + "/apply"
            self.assertEqual(
                self.post(
                    self.b,
                    route,
                    {
                        "approval_checksum": proposal["approval_checksum"],
                        "confirm": True,
                    },
                ).status_code,
                404,
            )
            self.assertEqual(
                self.post(
                    self.a,
                    route,
                    {"approval_checksum": "sha256:" + "0" * 64, "confirm": True},
                ).status_code,
                409,
            )
            self.assertEqual(
                self.post(
                    self.a,
                    route,
                    {
                        "approval_checksum": proposal["approval_checksum"],
                        "confirm": False,
                    },
                ).status_code,
                422,
            )
            applied = self.post(
                self.a,
                route,
                {"approval_checksum": proposal["approval_checksum"], "confirm": True},
            )
            self.assertEqual(applied.status_code, 200, applied.text)
            self.assertEqual(applied.json()["status"], "saved_draft")
            eid = applied.json()["experiment_id"]
            record = self.a.get("/api/v1/research/pairs/" + eid).json()
            self.assertEqual(record["draft"], proposal["payload"])
            self.assertEqual(record["runs"], [])
            self.assertEqual(
                self.post(
                    self.a,
                    route,
                    {
                        "approval_checksum": proposal["approval_checksum"],
                        "confirm": True,
                    },
                ).json()["status"],
                "already_applied",
            )
            refreshed = self.agent({"goal": "next_experiment"})
            self.assertIsNone(refreshed["proposal"])
            self.assertEqual(refreshed["next_actions"][0]["reference"], eid)
            self.assertIn(
                "independent fluent text review", refreshed["next_actions"][0]["action"]
            )
            again = self.agent(
                {
                    "goal": "prepare_pair",
                    "case_id": "P01",
                    "representation": r["trace"][-1]["observation"]["representation"],
                }
            )
            reused = self.post(
                self.a,
                "/agent/runs/" + again["id"] + "/apply",
                {
                    "approval_checksum": again["proposal"]["approval_checksum"],
                    "confirm": True,
                },
            )
            self.assertEqual(reused.json()["status"], "reused_existing")
            self.assertEqual(reused.json()["experiment_id"], eid)
            self.assertEqual(len(self.a.get("/api/v1/experiments").json()), 1)
            evidence = self.agent({"goal": "review_evidence"})
            self.assertEqual(
                evidence["trace"][0]["observation"]["outcomes_all_pairs"]["unresolved"],
                1,
            )
            self.assertEqual(evidence["trace"][0]["observation"]["paired_records"], 1)

    def test_typed_screen_and_no_secret_exposure(self):
        self.assertEqual(
            self.agent(
                {
                    "goal": "screen_transcript",
                    "case_id": "ISR-01",
                    "transcript": "आपकी किस्त ₹1,05,000 है।",
                }
            )["status"],
            "needs_input",
        )
        good = self.agent(
            {
                "goal": "screen_transcript",
                "case_id": "ISR-01",
                "transcript": "आपकी किस्त एक लाख पाँच हजार रुपये है।",
                "fictional_only": True,
            }
        )
        self.assertEqual(
            good["trace"][0]["observation"]["screen"]["status"], "automated_pass"
        )
        with patch.dict(
            "os.environ",
            {
                "SARVAM_API_KEY": "fixture-secret-value",
                "SARVAM_TTS_MODEL": "fixture-private-model",
                "SARVAM_TTS_VOICE": "fixture-private-voice",
            },
        ):
            r = self.agent({"goal": "workspace_audit"})
            self.assertFalse(
                any(
                    secret in str(r)
                    for secret in (
                        "fixture-secret-value",
                        "fixture-private-model",
                        "fixture-private-voice",
                    )
                )
            )
        with self.app.state.db.connect(write=True) as c:
            c.execute("UPDATE agent_runs SET result='{}' WHERE id=?", (good["id"],))
        self.assertEqual(
            self.a.get("/api/v1/agent/runs/" + good["id"]).status_code, 409
        )


if __name__ == "__main__":
    unittest.main()
