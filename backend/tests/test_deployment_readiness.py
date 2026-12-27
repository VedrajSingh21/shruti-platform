"""Offline operator readiness regression checks; never call a provider."""
import json
import os
import stat
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backup import backup
from preflight import inspect_database, report
from shruti_backend.config import Settings
from shruti_backend.db import Database
from shruti_backend.foundation.schema import SCHEMA_VERSION
from shruti_backend.main import create_app


class DeploymentReadinessTest(unittest.TestCase):
    def test_fresh_database_private_and_verified_backup_reopens(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "private" / "workspace.sqlite3"
            self.assertEqual(inspect_database(target)["state"], "new_database")
            self.assertFalse(target.exists())
            db = Database(target)
            with db.connect() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(target.stat().st_mode) & 0o077, 0)
                self.assertEqual(stat.S_IMODE(target.parent.stat().st_mode) & 0o077, 0)
            restored = root / "restored.sqlite3"
            backup(target, restored)
            self.assertEqual(inspect_database(restored)["state"], "ready")
            with self.assertRaises(ValueError):
                backup(target, restored)
            with Database(restored).connect() as conn:
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_readiness_detects_missing_media_without_provider_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = replace(Settings.load(), database=Path(directory) / "db.sqlite3",
                               foundation_enabled=False, live_enabled=False,
                               origin="http://localhost:3000")
            with TestClient(create_app(settings), base_url=settings.origin) as client:
                with patch("shruti_backend.main.media_available", return_value=False):
                    result = client.get("/api/v1/ready")
                    self.assertEqual(result.status_code, 503)
                    self.assertEqual(result.json()["status"], "degraded")
                    self.assertFalse(result.json()["provider_access_verified"])
                    self.assertEqual(result.json()["media_decoder"], "unavailable")
                with patch("shruti_backend.main.media_available", return_value=True):
                    result = client.get("/api/v1/ready")
                    self.assertEqual(result.status_code, 200)
                    self.assertFalse(result.json()["provider_access_verified"])

    def test_preflight_only_reports_presence_and_never_creates_database(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "absent.sqlite3"
            settings = replace(Settings.load(), database=target,
                               provider_key="isolated-test-key", preview_model="private-alias-test",
                               preview_voice="private-voice-test", smtp_password="isolated-test-password",
                               origin="http://localhost:3000", live_enabled=False,
                               foundation_enabled=False)
            with patch("preflight.executable_ready", return_value=True):
                result = report(settings)
            rendered = json.dumps(result)
            for secret in ("isolated-test-key", "private-alias-test", "private-voice-test",
                           "isolated-test-password", str(target)):
                self.assertNotIn(secret, rendered)
            self.assertEqual(result["provider_requests"], 0)
            self.assertTrue(result["checks"]["provider_key_configured"])
            self.assertFalse(result["checks"]["provider_credit_balance_verified"])
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
