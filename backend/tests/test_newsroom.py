"""End-to-end private newsroom tests using original fictional text and artificial PCM.

No provider inference or real journalist/listener verdicts are exercised here.
"""

from __future__ import annotations

import io
import tempfile
import unittest
import wave
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from shruti_backend.config import Settings
from shruti_backend.db import Database, digest, dumps
from shruti_backend.main import create_app
from test_platform import tone

LANGS = ["en-IN", "hi-IN", "mr-IN"]


def source_segments(buses=150):
    return [
        {
            "key": "transport",
            "text": f"The fictional Jaipur announcement describes {buses} electric buses.",
            "claims": [
                {
                    "key": "bus_count",
                    "kind": "number",
                    "value": str(buses),
                    "excerpt": str(buses),
                }
            ],
        },
        {
            "key": "budget",
            "text": "The fictional budget is ₹75 crore.",
            "claims": [
                {
                    "key": "budget_inr",
                    "kind": "currency",
                    "value": "750000000",
                    "excerpt": "₹75 crore",
                }
            ],
        },
    ]


def script_text(key, language, buses=150):
    if key == "budget":
        return {
            "en-IN": ("The fictional budget is ₹75 crore.", "₹75 crore"),
            "hi-IN": ("काल्पनिक बजट 75 करोड़ रुपये है।", "75 करोड़ रुपये"),
            "mr-IN": ("काल्पनिक अर्थसंकल्प 75 कोटी रुपये आहे.", "75 कोटी रुपये"),
        }[language]
    return {
        "en-IN": (
            f"The fictional announcement describes {buses} electric buses.",
            str(buses),
        ),
        "hi-IN": (f"काल्पनिक घोषणा में {buses} इलेक्ट्रिक बसें हैं।", str(buses)),
        "mr-IN": (f"काल्पनिक घोषणेत {buses} इलेक्ट्रिक बस आहेत.", str(buses)),
    }[language]


class NewsroomTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "newsroom.sqlite3"
        self.settings = replace(
            Settings.load(),
            database=self.path,
            origin="http://localhost:3000",
            local_auth=True,
            live_enabled=False,
            email_auth=False,
            smtp_host="",
            smtp_user="",
            smtp_password="",
            smtp_from="",
        )
        self.app = create_app(self.settings)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.clients = {}
        for name in ("owner", "editor", "reviewer", "outsider"):
            client = TestClient(self.app, base_url=self.settings.origin)
            client.__enter__()
            self.addCleanup(client.__exit__, None, None, None)
            self.clients[name] = client
            r = self.post(
                name,
                "/auth/register",
                {
                    "name": name,
                    "email": name + "@example.invalid",
                    "password": "fixture-only-password",
                    "accepted": True,
                },
            )
            self.assertEqual(r.status_code, 200, r.text)
        self.idx = 0

    def post(self, who, path, body):
        return self.clients[who].post("/api/v1" + path, headers=self.headers, json=body)

    def get(self, who, path):
        return self.clients[who].get("/api/v1" + path)

    def assert_ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def create(self):
        story = self.assert_ok(
            self.post(
                "owner",
                "/newsroom/stories",
                {
                    "title": "Fictional Jaipur transport update",
                    "source_language": "en-IN",
                    "target_languages": LANGS,
                    "segments": source_segments(),
                    "rights_confirmed": True,
                },
            ),
            201,
        )
        self.sid = story["id"]
        self.base = "/newsroom/stories/" + self.sid
        return story

    def approve_source(self, source, who="owner"):
        return self.assert_ok(
            self.post(
                who,
                self.base + "/sources/approve",
                {
                    "version": source["version"],
                    "checksum": source["checksum"],
                    "confirms_approved_source_and_claims": True,
                },
            )
        )

    def grant(self, who, role):
        invite = self.assert_ok(
            self.post(
                "owner",
                self.base + "/invites",
                {"role": role, "confirms_private_story_access": True},
            ),
            201,
        )
        result = self.assert_ok(
            self.post(who, "/newsroom/invites/claim", {"code": invite["code"]})
        )
        self.assertEqual(result["role"], role)
        self.assertEqual(
            self.post(
                "outsider", "/newsroom/invites/claim", {"code": invite["code"]}
            ).status_code,
            404,
        )
        return invite

    def prepare_script(
        self, key, language, version=1, buses=150, previous=0, who="owner"
    ):
        text, literal = script_text(key, language, buses)
        claim = "bus_count" if key == "transport" else "budget_inr"
        result = self.assert_ok(
            self.post(
                who,
                self.base + "/variants",
                {
                    "source_version": version,
                    "segment_key": key,
                    "language": language,
                    "expected_previous_version": previous,
                    "text": text,
                    "bindings": {claim: literal},
                    "delivery": {
                        "voice_label": "Local fixture voice",
                        "pace": 1.0,
                        "style": "news_narration",
                    },
                },
            ),
            201,
        )
        self.assertFalse(result["payload"]["screen"]["blocking"])
        result = self.assert_ok(
            self.post(
                who,
                self.base + f"/variants/{result['id']}/approve",
                {
                    "checksum": result["checksum"],
                    "confirms_translation_and_claim_fidelity": True,
                },
            )
        )
        return result

    def upload(self, who="owner", source="uploaded"):
        self.idx += 1
        r = self.clients[who].post(
            "/api/v1/anatomy/inspect",
            headers=self.headers,
            files={
                "file": (
                    "artificial-calibration.wav",
                    tone(120 + self.idx * 17),
                    "audio/wav",
                )
            },
            data={
                "rights_confirmed": "true",
                "source_type": source,
                "language": "hi-IN",
            },
        )
        return self.assert_ok(r)

    def attach(self, variant, who="owner", sample=None):
        sample = sample or self.upload(who)
        generation_path = self.base + f"/variants/{variant['id']}/generation-draft"
        generation_body = {
            "script_checksum": variant["checksum"],
            "confirm_draft_only": True,
        }
        generation = self.assert_ok(
            self.post(who, generation_path, generation_body), 201
        )
        self.assertEqual(generation["status"], "draft_only")
        self.assertEqual(generation["provider_calls"], 0)
        self.assertEqual(
            self.post(who, generation_path, generation_body).json()["id"],
            generation["id"],
        )
        r = self.post(
            who,
            self.base + f"/variants/{variant['id']}/audio",
            {
                "sample_id": sample["id"],
                "script_checksum": variant["checksum"],
                "source_kind": "synthetic_narration",
                "rights_confirmed": True,
                "allow_story_members": True,
                "generation_draft_id": generation["id"],
            },
        )
        asset = self.assert_ok(r, 201)
        self.assertEqual(asset["generation_draft"]["id"], generation["id"])
        self.assertEqual(asset["provenance"], "manually_attached_recording")
        return asset, sample

    def review(
        self,
        variant,
        asset,
        who="reviewer",
        transcript=None,
        note="",
        decision="approved",
        disclosure=True,
    ):
        aid = asset["id"]
        path = self.base + f"/assets/{aid}"
        heard = self.get(who, path + "/wav")
        self.assertEqual(
            heard.status_code, 200, heard.text if heard.status_code != 200 else ""
        )
        self.assertEqual(digest(heard.content), asset["sha256"])
        screen = self.assert_ok(
            self.post(
                who,
                path + "/screen",
                {
                    "transcript": transcript or variant["payload"]["text"],
                    "provenance": "manual",
                    "audio_digest": asset["sha256"],
                },
            ),
            201,
        )
        claims = list(variant["payload"]["bindings"])
        return self.post(
            who,
            path + "/review",
            {
                "screen_id": screen["id"],
                "script_checksum": variant["checksum"],
                "audio_digest": asset["sha256"],
                "decision": decision,
                "listened": True,
                "confirmed_claim_keys": claims if decision == "approved" else [],
                "editorial_fidelity_confirmed": decision == "approved",
                "disclosure_confirmed": disclosure,
                "note": note,
            },
        )

    def release(self):
        plan = self.assert_ok(self.get("owner", self.base + "/release-plan"))
        self.assertTrue(plan["ready"], plan["blockers"])
        result = self.assert_ok(
            self.post(
                "owner",
                self.base + "/releases",
                {"approval_checksum": plan["approval_checksum"], "confirm": True},
            ),
            201,
        )
        self.assertEqual(result["manifest_sha256"], digest(dumps(result["manifest"])))
        self.assertFalse(result["stale"])
        return result

    def test_three_language_correction_and_private_release(self):
        initial = self.create()
        self.grant("reviewer", "reviewer")
        self.assertEqual(self.get("outsider", self.base).status_code, 404)
        self.assertEqual(
            self.post(
                "reviewer",
                self.base + "/sources/approve",
                {
                    "version": 1,
                    "checksum": initial["source"]["checksum"],
                    "confirms_approved_source_and_claims": True,
                },
            ).status_code,
            403,
        )
        self.approve_source(initial["source"])
        original = {}
        for language in LANGS:
            for key in ("transport", "budget"):
                variant = self.prepare_script(key, language)
                asset, sample = self.attach(variant)
                self.assertEqual(
                    self.get(
                        "reviewer", "/anatomy/samples/" + sample["id"] + "/wav"
                    ).status_code,
                    404,
                )
                review = self.assert_ok(self.review(variant, asset), 201)
                self.assertTrue(review["claims"]["distinct_from_producer"])
                original[(language, key)] = {
                    "variant": variant,
                    "asset": asset,
                    "sample": sample,
                }
        old_release = self.release()
        self.assertEqual(len(old_release["manifest"]["segments"]), 6)
        audio = self.get(
            "owner", self.base + "/releases/" + old_release["id"] + "/audio/hi-IN"
        )
        self.assertEqual(audio.status_code, 200)
        with wave.open(io.BytesIO(audio.content), "rb") as w:
            self.assertEqual(w.getnframes(), 16000)
        self.assertEqual(digest(audio.content), audio.headers["x-shruti-audio-sha256"])
        # The editor corrects a single source segment. Prior approved budget audio is unchanged.
        body = {
            "expected_version": 1,
            "title": "Fictional Jaipur transport update",
            "segments": source_segments(175),
            "reason": "Fictional municipal correction: count changed.",
            "rights_confirmed": True,
        }
        changed = self.assert_ok(self.post("owner", self.base + "/sources", body), 201)
        self.assertEqual(len(changed["corrections"]), 1)
        self.assertEqual(changed["story"], self.assert_ok(self.get("owner", self.base)))
        self.assertEqual(changed["story"]["source"]["version"], 2)
        self.assertEqual(changed["story"]["source"]["payload"]["segments"][0]["claims"][0]["value"], "175")
        self.assertTrue(any(v["stale"] for v in changed["story"]["variants"]))
        impact = changed["corrections"][0]
        self.assertEqual(impact["segment_key"], "transport")
        self.assertEqual(impact["changed_claims"][0]["after"]["value"], "175")
        self.assertEqual(len(impact["affected_recordings"]), 3)
        self.assertEqual(
            self.post("owner", self.base + "/sources", body).status_code, 409
        )
        stale = self.assert_ok(
            self.get("owner", self.base + "/releases/" + old_release["id"] + "/export")
        )
        self.assertTrue(stale["stale"])
        self.assertEqual(stale["manifest_sha256"], old_release["manifest_sha256"])
        self.assertEqual(
            self.get(
                "owner", self.base + "/releases/" + old_release["id"] + "/audio/hi-IN"
            ).status_code,
            409,
        )
        self.assertFalse(self.get("owner", self.base + "/release-plan").json()["ready"])
        revised = self.approve_source(changed["source"])
        self.assertEqual(revised["version"], 2)
        states = self.get("owner", self.base).json()["language_status"]
        self.assertEqual(
            {r["state"] for r in states if r["segment_key"] == "budget"}, {"approved"}
        )
        self.assertEqual(
            {r["state"] for r in states if r["segment_key"] == "transport"},
            {"stale_source"},
        )
        old = original[("hi-IN", "transport")]
        self.assertEqual(
            self.post(
                "owner",
                self.base + f"/variants/{old['variant']['id']}/approve",
                {
                    "checksum": old["variant"]["checksum"],
                    "confirms_translation_and_claim_fidelity": True,
                },
            ).status_code,
            409,
        )
        correction_path = self.base + "/corrections/" + impact["id"]
        proposals = self.assert_ok(self.get("owner", correction_path + "/proposals"))
        self.assertEqual(proposals["provider_calls"], 0)
        self.assertEqual(len(proposals["items"]), 3)
        for proposed in proposals["items"]:
            self.assertEqual(proposed["status"], "draft_proposal")
            self.assertEqual(
                proposed["proposal"]["script"]["bindings"]["bus_count"], "175"
            )
            self.assertEqual(
                self.post(
                    "owner",
                    correction_path + "/apply",
                    {
                        "language": proposed["language"],
                        "approval_checksum": "0" * 64,
                        "confirm_local_draft_only": True,
                    },
                ).status_code,
                409,
            )
            variant = self.assert_ok(
                self.post(
                    "owner",
                    correction_path + "/apply",
                    {
                        "language": proposed["language"],
                        "approval_checksum": proposed["approval_checksum"],
                        "confirm_local_draft_only": True,
                    },
                ),
                201,
            )
            self.assertIsNone(variant["script_approval"])
            variant = self.assert_ok(
                self.post(
                    "owner",
                    self.base + f"/variants/{variant['id']}/approve",
                    {
                        "checksum": variant["checksum"],
                        "confirms_translation_and_claim_fidelity": True,
                    },
                )
            )
            asset, sample = self.attach(variant)
            self.assert_ok(self.review(variant, asset), 201)
        new_release = self.release()
        self.assertEqual(new_release["source_version"], 2)
        for item in new_release["manifest"]["segments"]:
            prev = original[(item["language"], item["segment_key"])]["asset"]["id"]
            if item["segment_key"] == "budget":
                self.assertEqual(item["asset_id"], prev)
                self.assertEqual(item["pinned_source_version"], 1)
            else:
                self.assertNotEqual(item["asset_id"], prev)
                self.assertEqual(item["bindings"]["bus_count"], "175")
        states = self.get("owner", self.base + "/corrections").json()["items"][0][
            "current_language_states"
        ]
        self.assertEqual(set(states.values()), {"approved"})
        self.assertEqual(
            self.post(
                "owner",
                "/anatomy/samples/" + old["sample"]["id"] + "/delete",
                {"confirm": True},
            ).status_code,
            409,
        )
        with self.app.state.db.connect() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM provider_reservations").fetchone()[0], 0
            )
            self.assertEqual(
                c.execute("SELECT count(*) FROM news_assets").fetchone()[0], 9
            )
        self.assertTrue(self.get("owner", self.base + "/audit").json()["items"])

    def test_editorial_gates_transcript_uncertainty_and_revocation(self):
        initial = self.create()
        self.grant("editor", "editor")
        self.grant("reviewer", "reviewer")
        self.assertEqual(
            self.post(
                "owner",
                self.base + "/sources/approve",
                {
                    "version": 1,
                    "checksum": "0" * 64,
                    "confirms_approved_source_and_claims": True,
                },
            ).status_code,
            409,
        )
        bad = {
            "source_version": 1,
            "segment_key": "transport",
            "language": "en-IN",
            "expected_previous_version": 0,
            "text": "The fictional announcement describes 175 buses.",
            "bindings": {"bus_count": "175"},
        }
        self.assertEqual(
            self.post("editor", self.base + "/variants", bad).status_code, 409
        )
        self.approve_source(initial["source"], "editor")
        self.assertEqual(
            self.post("reviewer", self.base + "/variants", bad).status_code, 403
        )
        draft = self.assert_ok(self.post("editor", self.base + "/variants", bad), 201)
        self.assertTrue(draft["payload"]["screen"]["blocking"])
        self.assertEqual(
            self.post(
                "editor",
                self.base + f"/variants/{draft['id']}/approve",
                {
                    "checksum": draft["checksum"],
                    "confirms_translation_and_claim_fidelity": True,
                },
            ).status_code,
            409,
        )
        variant = self.prepare_script("transport", "en-IN", previous=1, who="editor")
        self.assertEqual(
            self.post("editor", self.base + "/variants", bad).status_code, 409
        )
        asset, sample = self.attach(variant, "editor")
        path = self.base + f"/assets/{asset['id']}"
        screen = self.assert_ok(
            self.post(
                "reviewer",
                path + "/screen",
                {
                    "transcript": "The fictional announcement describes 175 buses.",
                    "provenance": "imported_asr",
                    "audio_digest": asset["sha256"],
                },
            ),
            201,
        )
        self.assertEqual(screen["result"]["status"], "suspected_discrepancy")
        review_body = {
            "screen_id": screen["id"],
            "script_checksum": variant["checksum"],
            "audio_digest": asset["sha256"],
            "decision": "approved",
            "listened": True,
            "confirmed_claim_keys": ["bus_count"],
            "editorial_fidelity_confirmed": True,
            "disclosure_confirmed": True,
            "note": "",
        }
        self.assertEqual(
            self.post("reviewer", path + "/review", review_body).status_code, 409
        )
        self.assertEqual(self.get("reviewer", path + "/wav").status_code, 200)
        self.assertEqual(
            self.post("reviewer", path + "/review", review_body).status_code, 409
        )
        review_body["note"] = (
            "Synthetic test-double independent review; screen discrepancy not evidence of synthesis failure."
        )
        review_body["disclosure_confirmed"] = False
        self.assertEqual(
            self.post("reviewer", path + "/review", review_body).status_code, 409
        )
        review_body["disclosure_confirmed"] = True
        self.assert_ok(self.post("reviewer", path + "/review", review_body), 201)
        self.assertEqual(self.get("reviewer", path).status_code, 200)
        fresh = self.assert_ok(
            self.post(
                "editor",
                path + "/screen",
                {
                    "transcript": variant["payload"]["text"],
                    "provenance": "manual",
                    "audio_digest": asset["sha256"],
                },
            ),
            201,
        )
        self.assertNotEqual(fresh["id"], screen["id"])
        state = next(
            x
            for x in self.get("owner", self.base).json()["language_status"]
            if x["segment_key"] == "transport" and x["language"] == "en-IN"
        )
        self.assertEqual(state["state"], "needs_audio_review")
        self.assertEqual(
            self.post("reviewer", path + "/review", review_body).status_code, 409
        )
        with self.app.state.db.connect() as c:
            reviewer_id = c.execute(
                "SELECT id FROM users WHERE email='reviewer@example.invalid'"
            ).fetchone()[0]
        self.assert_ok(
            self.post(
                "owner", self.base + f"/members/{reviewer_id}/revoke", {"confirm": True}
            )
        )
        self.assertEqual(self.get("reviewer", path + "/wav").status_code, 404)
        self.assertEqual(self.get("outsider", self.base + "/audit").status_code, 404)
        self.assertFalse(self.get("owner", self.base + "/release-plan").json()["ready"])

    def test_schema12_archive_boundary_and_actual_v11_upgrade(self):
        import sqlite3

        initial = self.create()
        self.grant("editor", "editor")
        # This disposable fixture contains a real existing story and memberships.
        # Remove only the new empty v12 tables to simulate the prior schema.
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute("PRAGMA foreign_keys=OFF")
            tables = c.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE 'news_ingestion_%' OR name LIKE 'news_intel_%' OR name LIKE 'news_edition%')"
            ).fetchall()
            for (name,) in tables:
                c.execute('DROP TABLE "' + name + '"')
            c.execute("PRAGMA user_version=11")
        Database(self.path)
        with self.app.state.db.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 16)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(
                c.execute("SELECT count(*) FROM news_sources").fetchone()[0], 1
            )
        self.assertEqual(
            self.post(
                "editor", self.base + "/archive", {"archived": True, "confirm": True}
            ).status_code,
            403,
        )
        self.assert_ok(
            self.post(
                "owner", self.base + "/archive", {"archived": True, "confirm": True}
            )
        )
        self.assertTrue(self.get("editor", self.base).json()["archived"])
        self.assertEqual(
            self.post(
                "owner",
                self.base + "/sources/approve",
                {
                    "version": 1,
                    "checksum": initial["source"]["checksum"],
                    "confirms_approved_source_and_claims": True,
                },
            ).status_code,
            409,
        )
        self.assertEqual(self.get("outsider", self.base).status_code, 404)
        members = self.assert_ok(self.get("owner", self.base + "/members"))
        editor_id = next(
            m["user_id"] for m in members["members"] if m["role"] == "editor"
        )
        self.assert_ok(
            self.post(
                "owner",
                self.base + "/members/" + editor_id + "/revoke",
                {"confirm": True},
            )
        )
        self.assertEqual(self.get("editor", self.base).status_code, 404)
        self.assert_ok(
            self.post(
                "owner", self.base + "/archive", {"archived": False, "confirm": True}
            )
        )
        self.assertFalse(self.get("owner", self.base).json()["archived"])
        self.approve_source(initial["source"])

    def test_schema13_additive_upgrade_preserves_existing_media_and_story(self):
        import sqlite3

        initial = self.create()
        sample = self.upload()
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute("PRAGMA foreign_keys=OFF")
            for (name,) in c.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE 'voice_analys%' OR name LIKE 'comparison_lab_%' OR name LIKE 'audio_refinement_%' OR name LIKE 'speech_verification_%')"
            ).fetchall():
                c.execute('DROP TABLE "' + name + '"')
            c.execute("PRAGMA user_version=12")
        Database(self.path)
        with self.app.state.db.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 16)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(c.execute("PRAGMA quick_check").fetchone()[0], "ok")
        self.assertEqual(
            self.get("owner", self.base).json()["source"]["checksum"],
            initial["source"]["checksum"],
        )
        self.assertEqual(
            self.get("owner", "/anatomy/samples/" + sample["id"] + "/wav").status_code,
            200,
        )

    def test_schema14_additive_upgrade_preserves_existing_media_and_story(self):
        import sqlite3

        initial = self.create()
        sample = self.upload()
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute("PRAGMA foreign_keys=OFF")
            for (name,) in c.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE 'voice_profile_%' OR name='voice_reference_profiles' OR name LIKE 'atlas_dataset%')"
            ).fetchall():
                c.execute('DROP TABLE "' + name + '"')
            c.execute("PRAGMA user_version=13")
        Database(self.path)
        with self.app.state.db.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 16)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(c.execute("PRAGMA quick_check").fetchone()[0], "ok")
            for table in ("voice_reference_profiles", "atlas_datasets"):
                self.assertEqual(c.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
        self.assertEqual(self.get("owner", self.base).json()["source"]["checksum"],initial["source"]["checksum"])
        self.assertEqual(self.get("owner", "/anatomy/samples/" + sample["id"] + "/wav").status_code,200)

    def test_schema15_upgrade_preserves_existing_records(self):
        import sqlite3

        initial = self.create()
        sample = self.upload()
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute("PRAGMA foreign_keys=OFF")
            tables = c.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND "
                "(name LIKE 'beta_%' OR name LIKE 'editorial_agent_%' OR name LIKE 'production_export%' OR name='production_releases')"
            ).fetchall()
            for (name,) in tables:
                c.execute('DROP TABLE "' + name + '"')
            c.execute("PRAGMA user_version=14")
        Database(self.path)
        with self.app.state.db.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 16)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(c.execute("PRAGMA quick_check").fetchone()[0], "ok")
            for table in ("beta_suites", "editorial_agent_sessions", "production_exports"):
                self.assertEqual(c.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
        self.assertEqual(
            self.get("owner", self.base).json()["source"]["checksum"],
            initial["source"]["checksum"],
        )
        self.assertEqual(
            self.get("owner", "/anatomy/samples/" + sample["id"] + "/wav").status_code, 200
        )

    def test_schema16_additive_review_tables_preserve_existing_records(self):
        import sqlite3

        initial = self.create()
        sample = self.upload()
        tables = ("news_edition_served", "comparison_blind_sessions", "beta_acoustic_reports")
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute("PRAGMA foreign_keys=OFF")
            for table in tables:
                c.execute(f"DROP TABLE IF EXISTS {table}")
            c.execute("PRAGMA user_version=15")
        Database(self.path)
        with self.app.state.db.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 16)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
            for table in tables:
                self.assertIsNotNone(c.execute("SELECT name FROM sqlite_master WHERE name=?", (table,)).fetchone())
        self.assertEqual(self.get("owner", self.base).json()["source"]["checksum"], initial["source"]["checksum"])
        self.assertEqual(self.get("owner", "/anatomy/samples/" + sample["id"] + "/wav").status_code, 200)

    def test_processed_narration_requires_modification_disclosure(self):
        initial = self.create()
        self.approve_source(initial["source"])
        variant = self.prepare_script("transport", "en-IN")
        wid = self.assert_ok(
            self.post("owner", "/workspaces", {"name": "Derivative fixture"}), 201
        )["id"]
        raw = tone(218)
        uploaded = self.assert_ok(
            self.clients["owner"].post(
                "/api/v1/audio/upload",
                headers=self.headers,
                data={
                    "workspace_id": wid,
                    "rights_confirmed": "true",
                    "declared_source": "human_reference",
                },
                files={"files": ("fixture.wav", raw, "audio/wav")},
            ),
            201,
        )["items"][0]
        edited = self.assert_ok(
            self.post(
                "owner",
                "/audio/" + uploaded["id"] + "/trim",
                {
                    "start_ms": 0,
                    "end_ms": min(350, uploaded["duration_ms"]),
                    "confirm": True,
                },
            ),
            201,
        )
        sample = self.assert_ok(
            self.post(
                "owner", "/audio/" + edited["id"] + "/inspect", {"language": "en-IN"}
            )
        )
        path = self.base + "/variants/" + variant["id"] + "/audio"
        body = {
            "sample_id": sample["id"],
            "script_checksum": variant["checksum"],
            "source_kind": "human_narration",
            "rights_confirmed": True,
            "allow_story_members": True,
        }
        self.assertEqual(self.post("owner", path, body).status_code, 422)
        attached = self.assert_ok(
            self.post(
                "owner", path, {**body, "confirms_modification_disclosure": True}
            ),
            201,
        )
        self.assertIn(
            "not the original", attached["modification_provenance"]["disclosure"]
        )
        self.assertEqual(
            self.review(variant, attached, who="owner", disclosure=False).status_code,
            409,
        )
        self.assert_ok(
            self.review(variant, attached, who="owner", disclosure=True), 201
        )
        detail = self.assert_ok(self.get("owner", self.base))
        status = next(
            x
            for x in detail["language_status"]
            if x["segment_key"] == "transport" and x["language"] == "en-IN"
        )
        self.assertEqual(status["state"], "approved")
        self.assertIn("modification_provenance", status)
        original = self.clients["owner"].get(
            "/api/v1/audio/" + uploaded["id"] + "/download"
        )
        self.assertEqual(original.content, raw)

    def test_corrupt_bytes_block_release_and_schema6_migration(self):
        initial = self.create()
        self.approve_source(initial["source"])
        v = self.prepare_script("transport", "en-IN")
        asset, sample = self.attach(v)
        self.assert_ok(self.review(v, asset, who="owner"), 201)
        with self.app.state.db.connect(write=True) as c:
            c.execute("UPDATE audio SET wav=? WHERE id=?", (tone(999), sample["id"]))
            c.execute("PRAGMA user_version=5")
        Database(self.path)
        with self.app.state.db.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 16)
            self.assertEqual(
                c.execute("SELECT count(*) FROM news_stories").fetchone()[0], 1
            )
        plan = self.get("owner", self.base + "/release-plan").json()
        self.assertFalse(plan["ready"])
        self.assertIn(
            "evidence_integrity_problem", {x["state"] for x in plan["blockers"]}
        )
        self.assertEqual(
            self.get("owner", self.base + f"/assets/{asset['id']}/wav").status_code, 409
        )

    def test_proposals_abstain_on_changed_editorial_context(self):
        initial = self.create()
        self.approve_source(initial["source"])
        self.prepare_script("transport", "en-IN")
        updated = source_segments(175)
        updated[0]["text"] += " The plan is provisional."
        correction = self.assert_ok(
            self.post(
                "owner",
                self.base + "/sources",
                {
                    "expected_version": 1,
                    "title": "Fictional Jaipur transport update",
                    "segments": updated,
                    "reason": "Number and important qualification changed.",
                    "rights_confirmed": True,
                },
            ),
            201,
        )
        self.approve_source(correction["source"])
        path = (
            self.base
            + "/corrections/"
            + correction["corrections"][0]["id"]
            + "/proposals"
        )
        self.assertEqual(
            {p["status"] for p in self.get("owner", path).json()["items"]},
            {"manual_script_required"},
        )
        revised = self.assert_ok(
            self.post(
                "owner",
                self.base + "/sources",
                {
                    "expected_version": 2,
                    "title": "Fictional Jaipur transport update",
                    "segments": updated,
                    "reason": "Editorial context requires full review.",
                    "rights_confirmed": True,
                    "invalidate_all": True,
                },
            ),
            201,
        )
        self.assertEqual(
            {x["segment_key"] for x in revised["corrections"]}, {"transport", "budget"}
        )


class EditorialScreenTest(unittest.TestCase):
    def test_numeric_boundaries_and_scaled_correction(self):
        from shruti_backend.newsroom.correction import replace_numeric_literal
        from shruti_backend.newsroom.verification import (
            decimal_value,
            exact_span,
            transcript_screen,
        )

        self.assertIsNone(exact_span("1500 buses", "150"))
        self.assertIsNone(exact_span("150,000 buses", "150"))
        self.assertEqual(exact_span("150 buses", "150"), [0, 3])
        self.assertEqual(decimal_value("₹75 crore"), 750000000)
        self.assertEqual(decimal_value("७५ कोटी रुपये"), 750000000)
        self.assertEqual(replace_numeric_literal("१५०", "150", "175"), "१७५")
        self.assertEqual(
            replace_numeric_literal("₹75 crore", "750000000", "800000000"), "₹80 crore"
        )
        self.assertIsNone(replace_numeric_literal("one hundred fifty", "150", "175"))
        self.assertEqual(
            transcript_screen({"bindings": {"count": "150"}}, "150,000 buses")[
                "status"
            ],
            "suspected_discrepancy",
        )
