"""Readiness checks for Shruti's single-node local deployment; no provider calls."""
import argparse
import importlib.metadata
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from shruti_backend.config import REPO_ROOT, Settings, load_dotenv
from shruti_backend.foundation.schema import SCHEMA_VERSION


def executable_ready(binary: str, argument: str = "-version") -> bool:
    if not shutil.which(binary):
        return False
    # Do not give external programs the provider or SMTP environment.
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "LANG", "LC_ALL"
    }}
    try:
        return subprocess.run([binary, argument], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=10, check=False, env=env).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def inspect_database(path: Path) -> dict:
    """No creation, migration, contents or path exposure for an existing DB."""
    if not path.exists():
        return {"state": "new_database", "current_schema": None}
    if not path.is_file():
        return {"state": "unavailable"}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as con:
            version = con.execute("PRAGMA user_version").fetchone()[0]
            intact = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        state = "ready" if version == SCHEMA_VERSION else (
            "backup_then_migrate" if version < SCHEMA_VERSION else "newer_schema")
        if not intact:
            state = "integrity_check_failed"
        result = {"state": state, "current_schema": version}
        if os.name == "posix":
            result["private_file_mode"] = not bool(path.stat().st_mode & 0o077)
        else:
            result["private_file_mode"] = "verify Windows ACL manually"
        return result
    except (OSError, sqlite3.Error):
        return {"state": "unavailable"}


def storage_ready(path: Path) -> bool:
    parent = path.absolute().parent
    # Probe the closest existing parent without initializing a user database.
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    try:
        with tempfile.TemporaryFile(dir=parent) as f:
            f.write(b"shruti-preflight")
            f.flush()
        return True
    except OSError:
        return False


def report(settings: Settings, *, production: bool = False) -> dict:
    packages = {}
    for name in ("fastapi", "uvicorn", "httpx", "pydantic", "python-multipart",
                 "numpy", "scipy", "soundfile", "pypdf"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    frontend = REPO_ROOT / "frontend"
    db = inspect_database(settings.database)
    checks = {
        "python_supported": sys.version_info >= (3, 11),
        "backend_dependencies_present": all(packages.values()),
        "node_on_path": executable_ready("node", "--version"),
        "npm_on_path": bool(shutil.which("npm")),
        "frontend_dependencies_present": (frontend / "node_modules").is_dir(),
        "production_build_present": (frontend / ".next" / "BUILD_ID").is_file(),
        "ffmpeg": executable_ready(settings.ffmpeg),
        "ffprobe": executable_ready(settings.ffprobe),
        "storage_write_probe": storage_ready(settings.database),
        "database": db,
        "expected_schema": SCHEMA_VERSION,
        "loopback_origin": urlsplit(settings.origin).hostname in ("localhost", "127.0.0.1", "::1"),
        "provider_key_configured": bool(settings.provider_key),
        "live_gate_enabled": settings.live_enabled,
        "foundation_gate_enabled": settings.foundation_enabled,
        "free_credit_attestation": settings.foundation_free_credits,
        "owner_configured": bool(settings.live_owner),
        "foundation_request_cap": settings.foundation_call_cap,
        "audio_upload_mib": settings.audio_upload_mib,
        "audio_storage_mib_per_owner": settings.audio_storage_mib,
        "audio_max_seconds": settings.audio_max_seconds,
        "provider_access_verified": False,
        "provider_credit_balance_verified": False,
        "public_hosting_verified": False,
    }
    required = ("python_supported", "backend_dependencies_present", "node_on_path",
                "npm_on_path", "frontend_dependencies_present", "ffmpeg", "ffprobe",
                "storage_write_probe", "loopback_origin")
    blockers = [key for key in required if not checks[key]]
    if production and not checks["production_build_present"]:
        blockers.append("production_build_present")
    if db["state"] not in ("ready", "new_database"):
        blockers.append("database_" + db["state"])
    if db.get("private_file_mode") is False:
        blockers.append("database_file_permissions")
    if settings.origin != "http://localhost:3000":
        blockers.append("launcher_requires_exact_default_origin")
    return {"local_prerequisites_met": not blockers,
            "blockers": blockers, "checks": checks, "backend_versions": packages,
            "provider_requests": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--production", action="store_true", help="Require existing Next.js build")
    args = parser.parse_args()
    load_dotenv()
    os.environ.setdefault("SHRUTI_DATABASE", str(REPO_ROOT / "private" / "shruti.sqlite3"))
    try:
        result = report(Settings.load(), production=args.production)
    except (ValueError, OSError):
        # Never print a raw config value or path in the report.
        print(json.dumps({"local_prerequisites_met": False, "blockers": ["invalid_configuration"],
                          "provider_requests": 0}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result["local_prerequisites_met"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
