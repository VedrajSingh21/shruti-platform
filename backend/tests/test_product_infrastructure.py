"""Startup infrastructure regression tests; no external network or provider calls."""
import tempfile
import time
import json
import sqlite3
import httpx
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from shruti_backend.config import Settings
from shruti_backend.db import Database, digest, dumps
from shruti_backend.provider import Sarvam, ProviderError
from backup import backup
from shruti_backend.jobs import claim, finish, process_one
from shruti_backend.main import create_app
from test_platform import tone


class InfrastructureTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.settings = replace(Settings.load(), database=Path(tmp.name) / "db.sqlite3",
                                origin="http://localhost:3000", local_auth=True, live_enabled=False)
        self.headers = {"Origin": self.settings.origin, "X-Shruti-Request": "1"}
        self.app = create_app(self.settings)
        # Drive the worker deterministically to test crash/restart, queue state and leases.
        mock = patch("shruti_backend.main.Worker.start")
        mock.start()
        self.addCleanup(mock.stop)
        close = patch("shruti_backend.main.Worker.close")
        close.start()
        self.addCleanup(close.stop)
        self.client = TestClient(self.app, base_url=self.settings.origin)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.register("first@example.invalid")

    def post(self, path, body):
        return self.client.post("/api/v1" + path, headers=self.headers, json=body)

    def get(self, path):
        return self.client.get("/api/v1" + path)

    def register(self, email):
        r = self.post("/auth/register", {"email": email, "name": "Test User",
                      "password": "test-not-real-secret", "accepted": True})
        self.assertEqual(r.status_code, 200, r.text)

    def dataset(self):
        r = self.post("/datasets", {"name": "Test", "language": "hi-IN", "license": "Synthetic test only"})
        self.assertEqual(r.status_code, 200, r.text)
        return self.get("/datasets").json()[0]["id"]

    def test_projects_attach_isolate_delete(self):
        did = self.dataset()
        p = self.post("/projects", {"name": "First project"})
        self.assertEqual(p.status_code, 201, p.text)
        pid = p.json()["id"]
        self.assertEqual(self.post("/projects", {"name": "First project"}).status_code, 409)
        link = {"kind": "dataset", "resource_id": did}
        for _ in range(2):
            r = self.post(f"/projects/{pid}/resources", link)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(len(r.json()["resources"]), 1)
        self.assertEqual(self.get("/projects").json()["total"], 1)
        r = self.client.patch(f"/api/v1/projects/{pid}", headers=self.headers, json={"name": "Renamed"})
        self.assertEqual(r.json()["name"], "Renamed")
        first_cookie = self.client.cookies.get("shruti_session")
        self.client.cookies.clear()
        self.register("second@example.invalid")
        self.assertEqual(self.get(f"/projects/{pid}").status_code, 404)
        self.assertEqual(self.get("/projects").json()["total"], 0)
        second = self.post("/projects", {"name": "Second project"}).json()["id"]
        self.assertEqual(self.post(f"/projects/{second}/resources", link).status_code, 404)
        self.client.cookies.clear()
        self.client.cookies.set("shruti_session", first_cookie)
        self.assertEqual(self.post(f"/projects/{pid}/delete", {"confirm": True}).status_code, 200)
        self.assertEqual(self.get(f"/datasets/{did}").status_code, 200)
        replacement = self.post("/projects", {"name": "Replacement"}).json()["id"]
        self.post(f"/projects/{replacement}/resources", link)
        self.assertEqual(self.post(f"/datasets/{did}/delete", {"confirm": True}).status_code, 200)
        self.assertEqual(self.get(f"/projects/{replacement}").json()["resources"], [])

    def test_job_idempotency_recovery_and_result(self):
        did = self.dataset()
        r = self.client.post("/api/v1/anatomy/inspect", headers=self.headers,
                             files={"file": ("test.wav", tone(180), "audio/wav")},
                             data={"dataset_id": did, "rights_confirmed": "true", "language": "hi-IN"})
        self.assertEqual(r.status_code, 200, r.text)
        version = self.get(f"/datasets/{did}").json()["dataset"]["version"]
        payload = {"dataset_id": did, "version": version, "idempotency_key": "validation-1"}
        r = self.post("/jobs/dataset-validation", payload)
        self.assertEqual(r.status_code, 202, r.text)
        jid = r.json()["id"]
        self.assertEqual(self.post("/jobs/dataset-validation", payload).json()["id"], jid)
        self.assertEqual(self.post("/jobs/dataset-validation", {**payload, "version": version + 1}).status_code, 409)
        # Simulate a worker dying and a subsequent process claiming its expired lease.
        db = Database(self.settings.database)
        stale = claim(db, clock=0)
        self.assertEqual(stale["id"], jid)
        self.assertTrue(process_one(Database(self.settings.database)))
        result = self.get(f"/jobs/{jid}").json()
        self.assertEqual(result["state"], "succeeded")
        self.assertEqual(result["attempts"], 2)
        self.assertTrue(result["result"]["valid_integrity"])
        self.assertEqual(len(result["result"]["samples"]), 1)
        self.assertFalse(finish(db, stale, error="stale_worker"))
        first_cookie = self.client.cookies.get("shruti_session")
        self.client.cookies.clear()
        self.register("second@example.invalid")
        self.assertEqual(self.get(f"/jobs/{jid}").status_code, 404)
        self.assertEqual(self.get("/jobs").json()["total"], 0)
        self.client.cookies.clear()
        self.client.cookies.set("shruti_session", first_cookie)
        self.assertEqual(self.get(f"/jobs/{jid}").json()["state"], "succeeded")
        self.assertEqual(self.post(f"/jobs/{jid}/delete", {"confirm": True}).status_code, 200)

    def test_cancel_stale_revision_and_lease_limits(self):
        did = self.dataset()
        payload = {"dataset_id": did, "version": 1, "idempotency_key": "validation-a"}
        jid = self.post("/jobs/dataset-validation", payload).json()["id"]
        self.assertEqual(self.post(f"/jobs/{jid}/cancel", {"confirm": True}).json()["state"], "cancelled")
        self.assertFalse(process_one(self.app.state.db))
        jid = self.post("/jobs/dataset-validation", {**payload, "idempotency_key": "validation-b"}).json()["id"]
        self.post(f"/datasets/{did}/update", {"name": "Edited", "language": "hi-IN", "license": "Synthetic"})
        self.assertTrue(process_one(self.app.state.db))
        self.assertEqual(self.get(f"/jobs/{jid}").json()["error"], "dataset_version_changed")
        jid = self.post("/jobs/dataset-validation", {**payload, "version": 2, "idempotency_key": "validation-c"}).json()["id"]
        for i in range(3):
            self.assertEqual(claim(self.app.state.db, clock=i*301)["id"], jid)
        self.assertIsNone(claim(self.app.state.db, clock=1000))
        self.assertEqual(self.get(f"/jobs/{jid}").json()["error"], "attempt_limit")

    def test_v3_agent_audit_preserved_in_v4_upgrade(self):
        db = self.app.state.db
        with db.connect(write=True) as c:
            uid = c.execute("SELECT id FROM users").fetchone()[0]
            c.execute("INSERT INTO agent_runs(id,owner,goal,status,result,result_digest,created) VALUES(?,?,?,?,?,?,?)",
                      ("fixture-agent", uid, "inspect", "completed", "{}", digest("{}"), "2026-12-25"))
            c.execute("PRAGMA user_version=3")
        migrated = Database(self.settings.database)
        with migrated.connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 10)
            self.assertEqual(c.execute("SELECT result_digest FROM agent_runs WHERE id='fixture-agent'").fetchone()[0], digest("{}"))

    def test_private_export_and_online_backup(self):
        r = self.post("/benchmarks/run", {"benchmark_slug": "indian-speech-v1"})
        self.assertEqual(r.status_code, 200, r.text)
        eid = r.json()["id"]
        exported = self.get(f"/experiments/{eid}/export")
        self.assertEqual(exported.status_code, 200, exported.text)
        doc = exported.json()
        self.assertEqual(doc["payload_sha256"], digest(dumps(doc["payload"])))
        self.assertEqual(doc["payload"]["kind"], "benchmark")
        target = self.settings.database.parent / "backup.sqlite3"
        backup(self.settings.database, target)
        # SQLite's connection context manager commits/rolls back, but does not
        # close the connection. Windows cannot unlink an open database file.
        with closing(sqlite3.connect(target)) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM experiments").fetchone()[0], 1)
        with self.assertRaises(ValueError):
            backup(self.settings.database, target)
        target.unlink()  # Assert that all backup/read handles have been released.
        self.assertFalse(target.exists())
        self.client.cookies.clear()
        self.register("second@example.invalid")
        self.assertEqual(self.get(f"/experiments/{eid}/export").status_code, 404)


class WorkerAndProviderTest(unittest.TestCase):
    def test_actual_worker_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = replace(Settings.load(), database=Path(tmp) / "test.sqlite3",
                               origin="http://localhost:3000", local_auth=True, live_enabled=False)
            app = create_app(settings)
            with TestClient(app, base_url=settings.origin) as c:
                headers = {"Origin": settings.origin, "X-Shruti-Request": "1"}
                self.assertEqual(c.get("/api/v1/ready").status_code, 200)
                self.assertEqual(c.post("/api/v1/auth/register", headers=headers, json={
                    "name": "Worker User", "email": "w@example.invalid",
                    "password": "not-a-real-password", "accepted": True}).status_code, 200)
                self.assertEqual(c.post("/api/v1/datasets", headers=headers, json={
                    "name": "Worker dataset", "language": "hi-IN", "license": "Test fixture"}).status_code, 200)
                did = c.get("/api/v1/datasets").json()[0]["id"]
                job = c.post("/api/v1/jobs/dataset-validation", headers=headers, json={
                    "dataset_id": did, "version": 1, "idempotency_key": "worker-test"}).json()
                for _ in range(50):
                    job = c.get("/api/v1/jobs/" + job["id"]).json()
                    if job["state"] == "succeeded":
                        break
                    time.sleep(0.1)
                self.assertEqual(job["state"], "succeeded", job)
            self.assertFalse(app.state.worker.thread.is_alive())

    def test_provider_response_size_and_error_contract(self):
        provider = Sarvam("fake-test-key", transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b"x" * (1024 * 1024 + 1))))
        try:
            with self.assertRaises(ProviderError) as caught:
                provider._call("asr", "/speech-to-text")
            self.assertEqual(caught.exception.kind, "response_too_large")
        finally:
            provider.close()


if __name__ == "__main__":
    unittest.main()

