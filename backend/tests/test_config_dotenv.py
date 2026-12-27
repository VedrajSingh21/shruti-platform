"""Verify server-side .env loading with a dummy key only."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from shruti_backend.config import Settings


class DotenvConfigTest(unittest.TestCase):
    def test_loads_dummy_key_without_enabling_live_calls_or_leaking_repr(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                "# local dev\nSARVAM_API_KEY='dummy-key-for-test'\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True):
                settings = Settings.load(env_path=env_file)
                self.assertEqual(settings.provider_key, "dummy-key-for-test")
                self.assertFalse(settings.live_enabled)
                self.assertFalse(settings.foundation_enabled)
                self.assertFalse(settings.foundation_free_credits)
                self.assertFalse(settings.asr_batch_free_credits)
                self.assertNotIn("dummy-key-for-test", repr(settings))

    def test_process_env_takes_precedence_over_dotenv(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text("SARVAM_API_KEY=from-dotenv\n", encoding="utf-8")
            with patch.dict(os.environ, {"SARVAM_API_KEY": "from-process"}, clear=True):
                settings = Settings.load(env_path=env_file)
                self.assertEqual(settings.provider_key, "from-process")


if __name__ == "__main__":
    unittest.main()
