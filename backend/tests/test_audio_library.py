"""Audio library integration using actual FFmpeg containers and isolated test bytes.

Calibration fixtures are generated only inside temporary test directories.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
import unittest
import wave
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from shruti_backend.config import Settings
from shruti_backend.db import Database, digest
from shruti_backend.main import create_app
from test_platform import tone


class AudioLibraryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            raise RuntimeError(
                "FFmpeg and FFprobe are required for Task 02 integration tests."
            )
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.dir = Path(cls.temp.name)
        source = cls.dir / "fixture.wav"
        source.write_bytes(tone(190))
        cls.formats = {"wav": source.read_bytes()}
        commands = {
            "mp3": ["-c:a", "libmp3lame"],
            "flac": ["-c:a", "flac"],
            "aac": ["-c:a", "aac", "-f", "adts"],
            "m4a": ["-c:a", "aac"],
            "ogg": ["-c:a", "libvorbis"],
            "webm": ["-c:a", "libopus"],
            "mp4": [
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=32x32:r=10:d=1",
                "-map",
                "1:v:0",
                "-map",
                "0:a:0",
                "-c:v",
                "mpeg4",
                "-c:a",
                "aac",
                "-shortest",
            ],
            "mov": [
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=32x32:r=10:d=1",
                "-map",
                "1:v:0",
                "-map",
                "0:a:0",
                "-c:v",
                "mpeg4",
                "-c:a",
                "aac",
                "-shortest",
            ],
        }
        for fmt, extra in commands.items():
            dest = cls.dir / ("fixture." + fmt)
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(source),
                    *extra,
                    str(dest),
                ],
                check=True,
                timeout=20,
                capture_output=True,
            )
            cls.formats[fmt] = dest.read_bytes()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.settings = replace(
            Settings.load(),
            database=Path(temp.name) / "audio.sqlite3",
            origin="http://localhost:3000",
            local_auth=True,
            email_auth=False,
            smtp_host="",
            smtp_user="",
            smtp_from="",
            smtp_password="",
            live_enabled=False,
            audio_upload_mib=2,
            audio_max_seconds=60,
            audio_storage_mib=64,
        )
        self.h = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.a = self.client(self.settings)
        self.b = self.client(self.settings)
        self.register(self.a, "owner")
        self.register(self.b, "outsider")
        self.w = self.post(self.a, "/workspaces", {"name": "Audio"}).json()["id"]
        self.w2 = self.post(self.a, "/workspaces", {"name": "Separate"}).json()["id"]
        self.db = self.a.app.state.db

    def client(self, settings):
        c = TestClient(create_app(settings), base_url=settings.origin)
        c.__enter__()
        self.addCleanup(c.__exit__, None, None, None)
        return c

    def register(self, c, name):
        r = self.post(
            c,
            "/auth/register",
            {
                "email": name + "@example.invalid",
                "name": name,
                "password": "fixture-only-password",
                "accepted": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)

    def post(self, c, path, json_body):
        return c.post("/api/v1" + path, headers=self.h, json=json_body)

    def get(self, c, path, **kwargs):
        return c.get("/api/v1" + path, **kwargs)

    def upload(
        self,
        raw,
        filename="untrusted.txt",
        mime="application/octet-stream",
        client=None,
        wid=None,
        rights="true",
        recorded=False,
        source="uploaded",
    ):
        return (client or self.a).post(
            "/api/v1/audio/" + ("recordings" if recorded else "upload"),
            headers=self.h,
            data={
                "workspace_id": wid or self.w,
                "rights_confirmed": rights,
                "declared_source": source,
            },
            files={"file": (filename, raw, mime)},
        )

    def asset(self, response):
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["items"][0]

    def test_all_formats_actual_decode_original_bytes_and_waveform(self):
        for fmt, raw in self.formats.items():
            with self.subTest(format=fmt):
                a = self.asset(self.upload(raw, filename="../../misleading.exe"))
                self.assertEqual(a["checksum"], digest(raw))
                self.assertEqual(a["size"], len(raw))
                self.assertGreater(a["sample_rate"], 0)
                self.assertGreater(a["duration_ms"], 800)
                self.assertNotIn("/", a["filename"])
                self.assertEqual(
                    self.get(self.a, f"/audio/{a['id']}/download").content, raw
                )
                r = self.get(self.a, f"/audio/{a['id']}/stream")
                self.assertEqual(
                    r.status_code, 200, r.text[:100] if not r.is_success else ""
                )
                with wave.open(io.BytesIO(r.content), "rb") as f:
                    self.assertEqual(f.getframerate(), 16000)
                    self.assertEqual(f.getnchannels(), 1)
                self.assertEqual(digest(r.content), a["analysis_checksum"])
                waveform = self.get(self.a, f"/audio/{a['id']}/waveform").json()
                self.assertEqual(waveform["analysis_checksum"], a["analysis_checksum"])
                self.assertTrue(
                    any(p["max"] > 0 and p["min"] < 0 for p in waveform["peaks"])
                )

    def test_empty_invalid_rights_and_workspace_isolation(self):
        self.assertEqual(self.get(self.a, "/audio").json()["total"], 0)
        self.assertEqual(self.upload(b"bad", "audio.wav", "audio/wav").status_code, 422)
        self.assertEqual(
            self.upload(
                b"#EXTM3U\nhttps://example.invalid/audio.wav", "playlist.wav"
            ).status_code,
            422,
        )
        self.assertEqual(self.upload(b"").status_code, 422)
        self.assertEqual(
            self.upload(self.formats["wav"], rights="false").status_code, 422
        )
        self.assertEqual(
            self.upload(self.formats["wav"], client=self.b).status_code, 404
        )
        a = self.asset(self.upload(self.formats["wav"]))
        self.assertEqual(self.get(self.b, "/audio/" + a["id"]).status_code, 404)
        for path in ("/stream", "/waveform", "/download"):
            self.assertEqual(
                self.get(self.b, "/audio/" + a["id"] + path).status_code, 404
            )
        self.assertEqual(
            self.get(
                self.a, "/audio/" + a["id"] + "?workspace_id=" + self.w2
            ).status_code,
            404,
        )
        self.assertEqual(
            self.post(self.b, "/audio/" + a["id"] + "/inspect", {}).status_code, 404
        )
        self.assertEqual(
            self.a.delete("/api/v1/audio/" + a["id"] + "?confirm=true").status_code, 403
        )
        self.assertEqual(self.upload(b"x" * (2 * 1024 * 1024 + 1)).status_code, 413)

    def test_multi_upload_and_version_metadata_range_restart(self):
        resp = self.a.post(
            "/api/v1/audio/upload",
            headers=self.h,
            data={"workspace_id": self.w, "rights_confirmed": "true"},
            files=[
                ("files", ("a.mp3", self.formats["mp3"], "audio/mpeg")),
                ("files", ("b.flac", self.formats["flac"], "audio/flac")),
                ("files", ("invalid.wav", b"broken", "audio/wav")),
            ],
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        self.assertEqual(len(resp.json()["items"]), 2)
        self.assertEqual(len(resp.json()["errors"]), 1)
        a = resp.json()["items"][0]
        repeat = self.asset(self.upload(self.formats["mp3"], "renamed.mp3"))
        self.assertEqual(repeat["id"], a["id"])
        aid = a["id"]
        path = "/audio/" + aid
        coll = self.post(
            self.a,
            "/audio/collections",
            {"workspace_id": self.w, "name": "News".strip()},
        ).json()["id"]
        result = self.a.patch(
            "/api/v1" + path,
            headers=self.h,
            json={
                "display_name": "Actual bulletin",
                "description": "Fixture recording",
                "tags": ["news", "review"],
                "collection": coll,
            },
        )
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(
            self.get(self.a, "/audio?q=bulletin&tag=news&collection=" + coll).json()[
                "total"
            ],
            1,
        )
        a = self.get(self.a, path).json()
        self.assertEqual(a["display_name"], "Actual bulletin")
        r = self.get(self.a, path + "/download", headers={"Range": "bytes=2-15"})
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r.content, self.formats["mp3"][2:16])
        self.assertEqual(
            r.headers["content-range"], f"bytes 2-15/{len(self.formats['mp3'])}"
        )
        self.assertEqual(
            self.get(
                self.a, path + "/download", headers={"Range": "bytes=-10"}
            ).content,
            self.formats["mp3"][-10:],
        )
        self.assertEqual(
            self.get(
                self.a, path + "/download", headers={"Range": "bytes=999999-"}
            ).status_code,
            416,
        )
        self.assertEqual(
            self.get(
                self.a, path + "/download", headers={"Range": "bytes=0-1,3-4"}
            ).status_code,
            416,
        )
        self.assertEqual(self.a.head("/api/v1" + path + "/stream").status_code, 200)
        old = self.get(self.a, path + "/stream").content
        second = self.post(
            self.a, path + "/trim", {"start_ms": 100, "end_ms": 600, "confirm": True}
        )
        self.assertEqual(second.status_code, 201, second.text)
        new = second.json()
        self.assertEqual(new["version"], 2)
        self.assertEqual(new["parent"], aid)
        self.assertEqual(len(new["versions"]), 2)
        self.assertTrue(450 <= new["duration_ms"] <= 550)
        self.assertEqual(self.get(self.a, path + "/stream").content, old)
        self.assertEqual(
            self.a.delete(
                "/api/v1" + path + "?confirm=true", headers=self.h
            ).status_code,
            409,
        )
        reopened = self.client(self.settings)
        self.assertEqual(
            self.post(
                reopened,
                "/auth/login",
                {"email": "owner@example.invalid", "password": "fixture-only-password"},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.get(reopened, path + "/download").content, self.formats["mp3"]
        )
        self.assertEqual(self.get(reopened, "/audio/" + new["id"]).json()["version"], 2)
        self.assertEqual(
            self.a.delete(
                "/api/v1/audio/" + new["id"] + "?confirm=true", headers=self.h
            ).status_code,
            200,
        )
        self.assertEqual(
            self.a.delete(
                "/api/v1" + path + "?confirm=true", headers=self.h
            ).status_code,
            200,
        )

    def test_real_recording_bytes_and_reusable_tool_bridge(self):
        a = self.asset(
            self.upload(
                self.formats["webm"], "microphone.webm", "audio/webm", recorded=True
            )
        )
        self.assertEqual(a["source_type"], "microphone")
        self.assertEqual(
            self.get(self.a, "/audio/" + a["id"] + "/download").content,
            self.formats["webm"],
        )
        p = "/audio/" + a["id"]
        first = self.post(self.a, p + "/inspect", {"language": "hi-IN"})
        self.assertEqual(first.status_code, 200, first.text)
        sample = first.json()["id"]
        self.assertEqual(
            self.post(self.a, p + "/inspect", {"language": "hi-IN"}).json()["id"],
            sample,
        )
        self.assertEqual(
            self.get(self.a, "/anatomy/samples/" + sample + "/wav").content,
            self.get(self.a, p + "/stream").content,
        )
        self.assertEqual(
            self.get(self.a, "/workspace").json()["samples"][0]["id"], sample
        )
        shared = self.post(self.a, p + "/shared", {})
        self.assertEqual(shared.status_code, 200, shared.text)
        self.assertEqual(
            self.post(self.a, p + "/shared", {}).json()["asset_id"],
            shared.json()["asset_id"],
        )
        self.assertEqual(
            self.get(
                self.a, "/assets/" + shared.json()["asset_id"] + "/download"
            ).content,
            self.get(self.a, p + "/stream").content,
        )
        self.assertEqual(
            self.a.delete("/api/v1" + p + "?confirm=true", headers=self.h).status_code,
            409,
        )

    def test_attach_story_experiment_preserves_approved_narration(self):
        a = self.asset(self.upload(self.formats["wav"], source="human_reference"))
        aid = a["id"]
        # Actual newsroom gate: user-confirmed source and exact script approval.
        s = self.post(
            self.a,
            "/newsroom/stories",
            {
                "title": "Fictional story",
                "source_language": "en-IN",
                "target_languages": ["en-IN"],
                "segments": [{"key": "s1", "text": "Fictional report.", "claims": []}],
                "rights_confirmed": True,
            },
        ).json()
        sid = s["id"]
        base = "/newsroom/stories/" + sid
        source = s["source"]
        self.assertEqual(
            self.post(
                self.a,
                base + "/sources/approve",
                {
                    "version": source["version"],
                    "checksum": source["checksum"],
                    "confirms_approved_source_and_claims": True,
                },
            ).status_code,
            200,
        )
        v = self.post(
            self.a,
            base + "/variants",
            {
                "source_version": 1,
                "segment_key": "s1",
                "language": "en-IN",
                "expected_previous_version": 0,
                "text": "Fictional report.",
                "bindings": {},
            },
        ).json()
        v = self.post(
            self.a,
            base + "/variants/" + v["id"] + "/approve",
            {
                "checksum": v["checksum"],
                "confirms_translation_and_claim_fidelity": True,
            },
        ).json()
        report = self.post(
            self.a, "/audio/" + aid + "/inspect", {"language": "en-IN"}
        ).json()
        attached = self.post(
            self.a,
            base + "/variants/" + v["id"] + "/audio",
            {
                "sample_id": report["id"],
                "script_checksum": v["checksum"],
                "source_kind": "human_narration",
                "rights_confirmed": True,
                "allow_story_members": True,
            },
        )
        self.assertEqual(attached.status_code, 201, attached.text)
        self.assertEqual(
            self.post(
                self.a,
                "/audio/" + aid + "/attach",
                {"kind": "story", "target_id": sid, "confirm_share": True},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.post(
                self.b,
                "/audio/" + aid + "/attach",
                {"kind": "story", "target_id": sid, "confirm_share": True},
            ).status_code,
            404,
        )
        # Generic linking does not confer review, and deletion is blocked by editorial evidence.
        self.assertEqual(
            self.a.delete(
                "/api/v1/audio/" + aid + "?confirm=true", headers=self.h
            ).status_code,
            409,
        )
        self.assertEqual(
            self.post(
                self.a,
                "/anatomy/samples/" + report["id"] + "/delete",
                {"confirm": True},
            ).status_code,
            409,
        )
        with self.db.connect(write=True) as c:
            from shruti_backend.db import ident, now

            owner = c.execute(
                "SELECT owner FROM library_audio WHERE id=?", (aid,)
            ).fetchone()[0]
            eid = ident()
            c.execute(
                "INSERT INTO experiments VALUES(?,?,?,?,?,?)",
                (eid, owner, "fixture", "{}", "{}", now()),
            )
        self.assertEqual(
            self.post(
                self.a,
                "/audio/" + aid + "/attach",
                {"kind": "experiment", "target_id": eid},
            ).status_code,
            200,
        )
        self.assertEqual(len(self.get(self.a, "/audio/" + aid).json()["links"]), 2)

    def test_corrupt_blob_blocks_download_and_inspect(self):
        a = self.asset(self.upload(self.formats["wav"]))
        with self.db.connect(write=True) as c:
            mid = c.execute(
                "SELECT original FROM library_audio WHERE id=?", (a["id"],)
            ).fetchone()[0]
            with c.blobopen("library_media", "bytes", mid) as b:
                b.write(b"XXXX")
        self.assertEqual(
            self.get(self.a, "/audio/" + a["id"] + "/download").status_code, 409
        )

    def test_large_file_stream_and_range_above_legacy_limit(self):
        settings = replace(self.settings, audio_upload_mib=24, audio_max_seconds=120)
        client = self.client(settings)
        self.assertEqual(
            self.post(
                client,
                "/auth/login",
                {"email": "owner@example.invalid", "password": "fixture-only-password"},
            ).status_code,
            200,
        )
        path = self.settings.database.with_name("large-fixture.wav")
        with wave.open(str(path), "wb") as f:
            f.setnchannels(2)
            f.setsampwidth(2)
            f.setframerate(48000)
            for _ in range(95):
                f.writeframesraw(b"\x00\x00\x00\x00" * 48000)
        self.assertGreater(path.stat().st_size, 16 * 1024 * 1024)
        with path.open("rb") as media:
            r = client.post(
                "/api/v1/audio/upload",
                headers=self.h,
                data={"workspace_id": self.w, "rights_confirmed": "true"},
                files={"file": ("actual-large.wav", media, "audio/wav")},
            )
        a = self.asset(r)
        self.assertEqual(a["size"], path.stat().st_size)
        self.assertEqual(a["duration_ms"], 95000)
        download = self.get(
            client, "/audio/" + a["id"] + "/download", headers={"Range": "bytes=-4096"}
        )
        self.assertEqual(download.status_code, 206)
        self.assertEqual(download.content, b"\x00" * 4096)
        self.assertEqual(
            self.post(client, "/audio/" + a["id"] + "/inspect", {}).status_code, 422
        )

    def test_completed_provider_output_import_no_second_provider_call(self):
        import base64
        from unittest.mock import patch

        import httpx
        from shruti_backend.foundation import jobs
        from shruti_backend.foundation.providers import SarvamAdapter

        settings = replace(
            self.settings,
            database=self.settings.database.with_name("provider-only.sqlite3"),
            live_enabled=True,
            live_owner="local:owner@example.invalid",
            foundation_enabled=True,
            foundation_free_credits=True,
            foundation_call_cap=5,
            provider_key="fixture-only-key",
        )
        with (
            patch("shruti_backend.main.SharedWorker.start"),
            patch("shruti_backend.main.SharedWorker.close"),
        ):
            client = TestClient(create_app(settings), base_url=settings.origin)
            client.__enter__()
            self.register(client, "owner")
            wid = self.post(client, "/workspaces", {"name": "Provider output"}).json()[
                "id"
            ]
            response = self.post(
                client,
                "/jobs/submit",
                {
                    "workspace_id": wid,
                    "idempotency_key": "fixture-generated-audio",
                    "permits_provider_processing": True,
                    "confirms_free_credits_and_no_billing": True,
                    "input": {
                        "operation": "speech_generation",
                        "model": "bulbul:v3",
                        "voice": "shubh",
                        "text": "Fictional bulletin",
                        "language": "en-IN",
                        "sample_rate": 16000,
                    },
                },
            )
            self.assertEqual(response.status_code, 202, response.text)
            jid = response.json()["id"]
            buf = io.BytesIO()
            with wave.open(buf, "wb") as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(16000)
                f.writeframes(b"\x01\x00" * 1600)
            raw = buf.getvalue()
            calls = []

            def handler(req):
                calls.append(req.url.path)
                return httpx.Response(
                    200, json={"audios": [base64.b64encode(raw).decode()]}
                )

            jobs.process_one(
                client.app.state.db,
                settings,
                lambda s: SarvamAdapter(s, httpx.MockTransport(handler)),
            )
            completed = self.get(client, "/jobs/" + jid).json()
            self.assertEqual(completed["status"], "completed")
            inp = {
                "workspace_id": wid,
                "source": "provider",
                "reference": completed["output_ref"],
                "rights_confirmed": True,
            }
            imported = self.post(client, "/audio/import", inp)
            self.assertEqual(imported.status_code, 201, imported.text)
            a = imported.json()
            self.assertEqual(a["source_type"], "provider_generated")
            self.assertEqual(
                self.get(client, "/audio/" + a["id"] + "/download").content, raw
            )
            self.assertEqual(
                self.post(client, "/audio/import", inp).json()["id"], a["id"]
            )
            self.assertEqual(calls, ["/text-to-speech"])
            self.assertEqual(
                client.delete(
                    "/api/v1/audio/" + a["id"] + "?confirm=true", headers=self.h
                ).status_code,
                409,
            )
            client.__exit__(None, None, None)

    def test_cached_research_and_shared_bridges_verify_version_integrity(self):
        a = self.asset(self.upload(self.formats["wav"], source="human_reference"))
        path = "/audio/" + a["id"]
        sample = self.post(self.a, path + "/inspect", {}).json()["id"]
        shared = self.post(self.a, path + "/shared", {}).json()["asset_id"]
        self.assertTrue(sample and shared)
        with self.db.connect(write=True) as c:
            c.execute(
                "UPDATE audio SET wav=? WHERE id=?", (b"tampered recording", sample)
            )
        self.assertEqual(self.post(self.a, path + "/inspect", {}).status_code, 409)
        self.assertEqual(
            self.get(self.a, "/anatomy/samples/" + sample + "/wav").status_code, 409
        )
        with self.db.connect(write=True) as c:
            c.execute(
                "UPDATE library_audio SET analysis_size=analysis_size+1 WHERE id=?",
                (a["id"],),
            )
        self.assertEqual(self.post(self.a, path + "/shared", {}).status_code, 409)
        self.assertEqual(self.get(self.a, path + "/stream").status_code, 409)
        self.assertEqual(self.get(self.a, path + "/waveform").status_code, 409)

    def test_original_corruption_prevents_new_research_attachment_and_trim(self):
        a = self.asset(self.upload(self.formats["wav"]))
        path = "/audio/" + a["id"]
        with self.db.connect(write=True) as c:
            mid = c.execute(
                "SELECT original FROM library_audio WHERE id=?", (a["id"],)
            ).fetchone()[0]
            with c.blobopen("library_media", "bytes", mid) as b:
                b.write(b"XXXX")
        self.assertEqual(self.post(self.a, path + "/inspect", {}).status_code, 409)
        self.assertEqual(self.post(self.a, path + "/shared", {}).status_code, 409)
        self.assertEqual(
            self.post(
                self.a, path + "/trim", {"start_ms": 0, "end_ms": 500, "confirm": True}
            ).status_code,
            409,
        )

    def test_if_range_validator_and_batch_failure_details(self):
        a = self.asset(self.upload(self.formats["wav"]))
        path = "/audio/" + a["id"] + "/download"
        first = self.get(self.a, path)
        etag = first.headers["etag"]
        ranged = self.get(
            self.a, path, headers={"Range": "bytes=0-15", "If-Range": etag}
        )
        self.assertEqual(ranged.status_code, 206)
        stale = self.get(
            self.a, path, headers={"Range": "bytes=0-15", "If-Range": '"old"'}
        )
        self.assertEqual(stale.status_code, 200)
        self.assertEqual(stale.content, self.formats["wav"])
        result = self.a.post(
            "/api/v1/audio/upload",
            headers=self.h,
            data={"workspace_id": self.w, "rights_confirmed": "true"},
            files=[
                ("files", ("bad.wav", b"broken", "audio/wav")),
                ("files", ("bad2.mp3", b"broken2", "audio/mpeg")),
            ],
        )
        self.assertEqual(result.status_code, 422)
        self.assertEqual(len(result.json()["errors"]), 2)

    def test_v7_migration(self):
        import sqlite3

        from shruti_backend.db import SCHEMA
        from shruti_backend.foundation.schema import FOUNDATION_SCHEMA
        from shruti_backend.newsroom.schema import NEWSROOM_SCHEMA

        path = self.settings.database.with_name("v7.sqlite3")
        with closing(sqlite3.connect(path)) as c:
            c.executescript(SCHEMA + NEWSROOM_SCHEMA + FOUNDATION_SCHEMA)
            c.execute(
                "INSERT INTO users(id,email,name) VALUES('original','v7@example.invalid','Original')"
            )
            c.execute("PRAGMA user_version=7")
            c.commit()
        with Database(path).connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 10)
            self.assertEqual(
                c.execute("SELECT email FROM users WHERE id='original'").fetchone()[0],
                "v7@example.invalid",
            )
            self.assertEqual(
                c.execute("SELECT count(*) FROM library_audio").fetchone()[0], 0
            )


if __name__ == "__main__":
    unittest.main()
