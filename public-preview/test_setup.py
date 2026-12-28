"""Isolated first-time setup helper tests. No network or real install."""
from argparse import Namespace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import setup_shruti as setup


def arguments(**kwargs):
    return Namespace(**{"check_only": False, "install_only": False, "yes": True, **kwargs})


def populate(root):
    for name in ("backend/launch.py", "backend/requirements.txt", "frontend/package-lock.json"):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()


class SetupTest(unittest.TestCase):
    def test_existing_database_is_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            populate(root)
            (root / "private").mkdir()
            data = root / "private/shruti.sqlite3"
            data.write_bytes(b"original")
            with patch.object(setup, "HERE", root), patch.object(setup, "run") as run:
                with self.assertRaises(RuntimeError):
                    setup.install(arguments())
                run.assert_not_called()
                self.assertEqual(data.read_bytes(), b"original")

    def test_existing_folder_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "shruti-platform").mkdir()
            with patch.object(setup, "HERE", root), patch.object(setup, "run") as run:
                with self.assertRaises(RuntimeError):
                    setup.install(arguments())
                run.assert_not_called()

    def test_check_only_does_not_install(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with patch.object(setup, "HERE", root), patch.object(setup, "verify_prerequisites", return_value=("npm", "git")), patch.object(setup, "run") as run:
                self.assertEqual(setup.install(arguments(check_only=True)), 0)
                run.assert_not_called()
                self.assertFalse((root / "shruti-platform").exists())

    def test_extracted_source_install_only_uses_real_commands(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            populate(root)
            with patch.object(setup, "HERE", root), patch.object(setup, "verify_prerequisites", return_value=("npm", None)), patch.object(setup, "run") as run:
                self.assertEqual(setup.install(arguments(install_only=True)), 0)
                self.assertEqual(len(run.call_args_list), 3)
                self.assertEqual(run.call_args_list[2].args[0], ["npm","--prefix","frontend","ci","--legacy-peer-deps"])
                self.assertNotIn("launch.py", str(run.call_args_list))

if __name__ == "__main__":
    unittest.main()
