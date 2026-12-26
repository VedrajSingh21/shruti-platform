"""Integration tests for the full data and research workflow.

Every WAV below is an artificial calibration tone. Provider and human judgments
are test doubles in disposable databases, never real speech evidence.
"""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from shruti_backend.config import Settings
from shruti_backend.main import create_app
from shruti_backend.provider import ProviderResult
from test_platform import tone


class CompleteResearchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(self.tmp.name) / "test.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            live_enabled=True,
            live_owner="local:owner@example.invalid",
            tts_cap=12,
            asr_cap=16,
        )
        self.app = create_app(self.settings)
        self.owner = TestClient(self.app, base_url=self.settings.origin)
        self.owner.__enter__()
        self.addCleanup(self.owner.__exit__, None, None, None)
        self.reviewer = TestClient(self.app, base_url=self.settings.origin)
        self.reviewer.__enter__()
        self.addCleanup(self.reviewer.__exit__, None, None, None)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.register(self.owner, "Owner")
        self.register(self.reviewer, "Reviewer")

    def post(self, c, path, **kwargs):
        return c.post("/api/v1" + path, headers=self.headers, **kwargs)

    def get(self, c, path):
        return c.get("/api/v1" + path)

    def register(self, c, name):
        r = self.post(
            c,
            "/auth/register",
            json={
                "email": name.lower() + "@example.invalid",
                "name": name,
                "password": "fictional-test-password",
                "accepted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)

    def upload(self, freq, dataset=None, source="uploaded"):
        form = {"rights_confirmed": "true", "source_type": source, "language": "hi-IN"}
        if dataset:
            form["dataset_id"] = dataset
        r = self.post(
            self.owner,
            "/anatomy/inspect",
            files={"file": ("calibration.wav", tone(freq), "audio/wav")},
            data=form,
        )
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_dataset_revision_manifest_profile_and_isolation(self):
        data = self.post(
            self.owner,
            "/datasets",
            json={
                "name": "Original signals",
                "language": "und",
                "license": "Private calibration",
            },
        ).json()
        did = data[0]["id"]
        a = self.upload(180, did)
        b = self.upload(220)
        held = self.upload(260)
        self.assertEqual(self.get(self.reviewer, "/datasets/" + did).status_code, 404)
        self.assertEqual(
            self.post(
                self.reviewer,
                "/datasets/assign",
                json={"sample_id": b["id"], "dataset_id": did, "confirm": True},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.post(
                self.owner,
                "/datasets/assign",
                json={"sample_id": b["id"], "dataset_id": did, "confirm": True},
            ).status_code,
            200,
        )
        detail = self.get(self.owner, "/datasets/" + did + "/validate").json()
        self.assertTrue(detail["valid_integrity"])
        self.assertEqual(len(detail["samples"]), 2)
        rev = detail["dataset"]["version"]
        snap = self.post(
            self.owner,
            "/datasets/" + did + "/snapshot",
            json={"version": rev, "confirm": True},
        )
        self.assertEqual(snap.status_code, 200, snap.text)
        self.assertEqual(
            self.post(
                self.owner,
                "/datasets/" + did + "/snapshot",
                json={"version": rev, "confirm": True},
            ).status_code,
            409,
        )
        self.assertEqual(
            self.post(
                self.owner,
                "/anatomy/samples/" + a["id"] + "/metadata",
                json={
                    "transcript": "Artificial calibration tone",
                    "language": "und",
                    "rights_confirmed": True,
                },
            ).status_code,
            200,
        )
        current = self.get(self.owner, "/datasets/" + did).json()
        self.assertGreater(current["dataset"]["version"], rev)
        stable = self.get(
            self.owner, "/datasets/" + did + "/snapshots/" + snap.json()["id"]
        ).json()
        self.assertEqual(stable["manifest_sha256"], snap.json()["manifest_sha256"])
        self.assertFalse(stable["manifest"]["samples"][0]["transcript_present"])
        self.assertEqual(
            self.post(
                self.owner,
                "/datasets/" + did + "/snapshot",
                json={"version": rev, "confirm": True},
            ).status_code,
            409,
        )
        p = self.post(
            self.owner,
            "/profiles",
            json={"name": "Calibration profile", "sample_ids": [a["id"], b["id"]]},
        ).json()
        result = self.post(
            self.owner,
            "/profiles/compare",
            json={"profile_id": p["id"], "sample_id": held["id"]},
        )
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(
            self.post(
                self.owner,
                "/profiles/compare",
                json={"profile_id": p["id"], "sample_id": a["id"]},
            ).status_code,
            400,
        )
        longform = self.post(
            self.owner,
            "/research/longform",
            json={
                "sample_ids": [b["id"], held["id"]],
                "contiguous_order_confirmed": True,
            },
        )
        self.assertEqual(longform.status_code, 200, longform.text)
        self.assertEqual(longform.json()["longform"]["duration_seconds"], 2)
        self.assertGreater(longform.json()["longform"]["pitch_hz_per_minute"], 0)
        # Explicit integrity failure from disposable database mutation.
        with self.app.state.db.connect(write=True) as c:
            c.execute("UPDATE audio SET wav=? WHERE id=?", (tone(370), b["id"]))
        self.assertFalse(
            self.get(self.owner, "/datasets/" + did + "/validate").json()[
                "valid_integrity"
            ]
        )

    def test_complete_review_and_five_fresh_confirmation_pairs(self):
        catalog = self.get(self.owner, "/catalog").json()
        self.assertEqual(len(catalog["cases"]), 12)
        self.assertNotIn("P06", {x["id"] for x in catalog["cases"]})
        root = self.post(
            self.owner,
            "/tts/generate",
            json={
                "case_id": "ISR-01",
                "baseline": "आपकी किस्त एक लाख पाँच हजार रुपये है।",
                "variant": "आपकी किस्त ₹1,05,000 है।",
            },
        ).json()
        meta = ProviderResult("artificial-fixture-request", 4, [], None)
        service = MagicMock()
        service.synthesize.side_effect = [(tone(150 + i * 13), meta) for i in range(12)]
        service.transcribe.return_value = ("Mock transcript only", meta)

        def execute(record, expected_order):
            payload = {
                "experiment_id": record["id"],
                "exact_checksum": record["checksum"],
                "independent_reviewer": "Independent script reviewer fixture",
                "independent_review_confirmed": True,
                "free_credit_confirmed": True,
                "fictional_only": True,
            }
            r = self.post(self.owner, "/tts/execute", json=payload)
            self.assertEqual(r.status_code, 202, r.text)
            d = self.get(self.owner, "/research/pairs/" + record["id"]).json()
            self.assertEqual([run["role"] for run in d["runs"]], expected_order)
            self.assertTrue(all(x["stage"] == "complete" for x in d["runs"]))
            self.assertEqual(
                self.post(self.owner, "/tts/execute", json=payload).status_code, 409
            )
            return d

        def review(record, detail):
            r = self.post(
                self.owner,
                "/research/pairs/" + record["id"] + "/invite",
                json={"rights_to_share": True, "independent_listening": True},
            )
            self.assertEqual(r.status_code, 200, r.text)
            code = r.json()["invitation_code"]
            self.assertEqual(
                self.post(
                    self.owner, "/research/listening/claim", json={"code": code}
                ).status_code,
                403,
            )
            iid = self.post(
                self.reviewer, "/research/listening/claim", json={"code": code}
            ).json()["review_id"]
            d = self.get(self.reviewer, "/research/listening/" + iid).json()
            self.assertFalse(d["revealed"])
            self.assertNotIn("role", d["trials"][0])
            self.assertNotIn("expected", d["trials"][0])
            self.assertEqual(
                self.get(
                    self.reviewer,
                    "/anatomy/samples/" + detail["runs"][0]["sample_id"] + "/wav",
                ).status_code,
                404,
            )
            for idx, t in enumerate(d["trials"]):
                path = "/research/listening/" + iid + "/" + t["id"]
                self.assertEqual(
                    self.post(
                        self.reviewer,
                        path + "/judgment",
                        json={"judgment": "human_verified_pass", "independent": True},
                    ).status_code,
                    409,
                )
                self.assertEqual(
                    self.post(
                        self.reviewer,
                        path + "/heard",
                        json={"heard": "Synthetic test double", "listened": True},
                    ).status_code,
                    409,
                )
                self.assertEqual(
                    self.get(self.reviewer, path + "/wav").status_code, 200
                )
                self.assertEqual(
                    self.post(
                        self.reviewer,
                        path + "/heard",
                        json={"heard": "Synthetic test double", "listened": True},
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    self.post(
                        self.reviewer,
                        path + "/heard",
                        json={"heard": "Attempted edit", "listened": True},
                    ).status_code,
                    409,
                )
                if idx == 0:
                    self.assertFalse(
                        self.get(self.reviewer, "/research/listening/" + iid).json()[
                            "revealed"
                        ]
                    )
            revealed = self.get(self.reviewer, "/research/listening/" + iid).json()
            self.assertTrue(revealed["revealed"])
            for t in revealed["trials"]:
                j = (
                    "human_verified_pass"
                    if t["role"] == "baseline"
                    else "human_confirmed_speech_failure"
                )
                path = "/research/listening/" + iid + "/" + t["id"] + "/judgment"
                self.assertEqual(
                    self.post(
                        self.reviewer, path, json={"judgment": j, "independent": True}
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    self.post(
                        self.reviewer, path, json={"judgment": j, "independent": True}
                    ).status_code,
                    409,
                )
            self.assertEqual(
                self.get(self.owner, "/research/pairs/" + record["id"]).json()[
                    "listening"
                ]["matched_outcome"],
                "B",
            )

        with (
            patch.dict(
                "os.environ",
                {
                    "SARVAM_API_KEY": "mock-key",
                    "SARVAM_TTS_MODEL": "mock-model",
                    "SARVAM_TTS_VOICE": "mock-voice",
                },
            ),
            patch("shruti_backend.live.Sarvam", return_value=service),
        ):
            first = execute(root, ["baseline", "variant"])
            review(root, first)
            self.assertEqual(
                self.get(self.owner, "/research/pairs/" + root["id"]).json()[
                    "confirmation"
                ]["repeat_count"],
                0,
            )
            for i in range(1, 6):
                repeat = self.post(
                    self.owner, "/research/pairs/" + root["id"] + "/repeat", json={}
                )
                self.assertEqual(repeat.status_code, 200, repeat.text)
                record = repeat.json()
                self.assertEqual(record["checksum"], root["checksum"])
                if i == 1:
                    with patch.dict(
                        "os.environ", {"SARVAM_TTS_VOICE": "different-test-voice"}
                    ):
                        refused = self.post(
                            self.owner,
                            "/tts/execute",
                            json={
                                "experiment_id": record["id"],
                                "exact_checksum": record["checksum"],
                                "independent_reviewer": "Independent reviewer",
                                "independent_review_confirmed": True,
                                "free_credit_confirmed": True,
                                "fictional_only": True,
                            },
                        )
                        self.assertEqual(refused.status_code, 409)
                d = execute(
                    record,
                    ["variant", "baseline"] if i % 2 else ["baseline", "variant"],
                )
                review(record, d)
            self.assertEqual(
                self.post(
                    self.owner, "/research/pairs/" + root["id"] + "/repeat", json={}
                ).status_code,
                409,
            )
            summary = self.get(self.owner, "/research/pairs/" + root["id"]).json()[
                "confirmation"
            ]
            self.assertEqual(summary["counts"]["B"], 5)
            self.assertEqual(summary["baseline_failures"], 0)
            self.assertEqual(summary["variant_failures"], 5)
            self.assertTrue(summary["threshold_reached"])
            diagnosis = self.get(self.owner, "/debugger/cases/" + root["id"]).json()
            self.assertEqual(diagnosis["confirmation"]["outcomes"]["B"], 5)
            self.assertTrue(diagnosis["confirmation"]["threshold_reached"])
            self.assertEqual(
                diagnosis["candidate_workaround"]["verification"],
                "repeated_descriptive_support",
            )
            last_repeat = diagnosis["confirmation"]["runs"][-1]["experiment_id"]
            with self.app.state.db.connect(write=True) as c:
                sid = c.execute(
                    "SELECT sample_id FROM research_runs WHERE experiment=? LIMIT 1",
                    (last_repeat,),
                ).fetchone()[0]
                c.execute("UPDATE audio SET wav=? WHERE id=?", (tone(950), sid))
            invalidated = self.get(self.owner, "/debugger/cases/" + root["id"]).json()
            self.assertEqual(invalidated["confirmation"]["outcomes"]["unresolved"], 1)
            self.assertIsNone(invalidated["confirmation"]["threshold_reached"])
            self.assertEqual(
                invalidated["candidate_workaround"]["verification"],
                "one_matched_pair_only",
            )
            report = self.get(self.owner, "/reports").json()["researchEvidence"][
                "groups"
            ][0]
            self.assertIsNone(report["threshold_reached"])
            self.assertEqual(report["confirmation_outcomes"]["unresolved"], 1)
            self.assertEqual(service.synthesize.call_count, 12)
            self.assertEqual(service.transcribe.call_count, 12)
            self.assertFalse(
                self.get(self.owner, "/research/readiness").json()["can_reserve_pair"]
            )
            self.assertNotIn("mock-key", str(self.get(self.owner, "/reports").json()))

    def test_asr_controls_false_alarm_and_duplicate_guards(self):
        a = self.upload(180, source="human_reference")
        b = self.upload(220, source="human_reference")
        # Human labels are deliberately simulated in this test, not actual human recordings.
        common = {
            "case_id": "ISR-01",
            "independent_reviewer": "Independent fixture",
            "independent_review_confirmed": True,
            "consent_to_provider": True,
            "fictional_only": True,
            "free_credit_confirmed": True,
        }
        meta = ProviderResult("mock-asr-only", 5, [], None)
        service = MagicMock()
        service.transcribe.side_effect = [
            ("आपकी किस्त पचास रुपये है।", meta),
            ("आपकी किस्त एक लाख पाँच हजार रुपये है।", meta),
        ]
        with (
            patch.dict("os.environ", {"SARVAM_API_KEY": "mock-key"}),
            patch("shruti_backend.controls.Sarvam", return_value=service),
        ):
            correct = {
                **common,
                "sample_id": a["id"],
                "truth": "correct",
                "known_spoken_text": "आपकी किस्त एक लाख पाँच हजार रुपये है।",
            }
            incorrect = {
                **common,
                "sample_id": b["id"],
                "truth": "incorrect",
                "known_spoken_text": "आपकी किस्त पचास रुपये है।",
            }
            r = self.post(self.owner, "/research/controls", json=correct)
            self.assertEqual(r.status_code, 202, r.text)
            self.assertEqual(
                self.post(self.owner, "/research/controls", json=correct).status_code,
                409,
            )
            r = self.post(self.owner, "/research/controls", json=incorrect)
            self.assertEqual(r.status_code, 202, r.text)
            summary = self.get(self.owner, "/research/controls").json()
            self.assertEqual(
                summary["counts"],
                {
                    "correct_resolved": 1,
                    "incorrect_resolved": 1,
                    "false_alarms": 1,
                    "missed_errors": 1,
                    "unresolved": 0,
                },
            )
            self.assertEqual(service.transcribe.call_count, 2)
            self.assertEqual(service.synthesize.call_count, 0)
            self.assertEqual(
                self.get(self.reviewer, "/research/controls").json()["controls"], []
            )

    def test_schema_upgrade_and_interrupted_reservation(self):
        import sqlite3

        from shruti_backend.db import SCHEMA, Database, ident, now

        path = Path(self.tmp.name) / "upgrade.sqlite3"
        c = sqlite3.connect(path)
        c.executescript(SCHEMA.split("CREATE TABLE IF NOT EXISTS research_runs")[0])
        c.execute("PRAGMA user_version=1")
        c.execute(
            "INSERT INTO users VALUES(?,?,?,?,NULL)",
            ("old-owner", "old@example.invalid", "Existing user", "old-hash"),
        )
        c.execute(
            "INSERT INTO datasets(id,owner,name,category,language,license,created) VALUES(?,?,?,?,?,?,?)",
            (
                "old-dataset",
                "old-owner",
                "Existing dataset",
                "Human speech",
                "und",
                "Private",
                now(),
            ),
        )
        c.commit()
        c.close()
        db = Database(path)
        with db.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 10)
            self.assertEqual(
                c.execute("SELECT name FROM datasets").fetchone()[0], "Existing dataset"
            )
            self.assertEqual(
                c.execute("SELECT name FROM users").fetchone()[0], "Existing user"
            )
        root = self.post(
            self.owner,
            "/tts/generate",
            json={"baseline": "एक सौ रुपये", "variant": "₹100"},
        ).json()
        uid = self.get(self.owner, "/auth/session").json()["user"]["id"]
        with self.app.state.db.connect(write=True) as c:
            c.execute(
                "INSERT INTO provider_reservations VALUES(?,?,?,?,?,?)",
                (ident(), uid, root["id"], 2, 2, now()),
            )
            c.execute(
                "INSERT INTO research_runs(id,experiment,owner,role,ordinal,settings_digest,stage,created,updated) VALUES(?,?,?,?,?,?,'tts_started',?,?)",
                (
                    ident(),
                    root["id"],
                    uid,
                    "baseline",
                    0,
                    "fixture-settings",
                    now(),
                    now(),
                ),
            )
        self.assertEqual(
            self.post(
                self.reviewer,
                "/tts/close-interrupted",
                json={"experiment_id": root["id"], "confirm": True},
            ).status_code,
            404,
        )
        r = self.post(
            self.owner,
            "/tts/close-interrupted",
            json={"experiment_id": root["id"], "confirm": True},
        )
        self.assertEqual(r.status_code, 200, r.text)
        d = self.get(self.owner, "/research/pairs/" + root["id"]).json()
        self.assertEqual(d["runs"][0]["stage"], "interrupted")
        self.assertEqual(
            self.get(self.owner, "/research/readiness").json()[
                "remaining_tts_reservations"
            ],
            10,
        )


if __name__ == "__main__":
    unittest.main()
