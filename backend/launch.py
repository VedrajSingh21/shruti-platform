"""Start the existing Next frontend and private API on loopback."""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from shruti_backend.config import load_dotenv
from shruti_backend.audio_library.media import available as media_available
from shruti_backend.config import Settings

ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local-account",
        action="store_true",
        help="Enable loopback-only development accounts without SMTP; otherwise configured email/Google/GitHub with OTP.",
    )
    parser.add_argument(
        "--production",
        action="store_true",
        help="Serve already built Next application.",
    )
    args = parser.parse_args()
    env = os.environ.copy()
    env.setdefault("SHRUTI_APP_ORIGIN", "http://localhost:3000")
    env.setdefault("SHRUTI_DATABASE", str(ROOT / "private" / "shruti.sqlite3"))
    if env["SHRUTI_APP_ORIGIN"].rstrip("/") != "http://localhost:3000":
        raise SystemExit("This launcher is private loopback only: set SHRUTI_APP_ORIGIN=http://localhost:3000.")
    if args.local_account:
        env["SHRUTI_LOCAL_AUTH"] = "1"
    if not media_available(Settings.load()):
        raise SystemExit("Install FFmpeg and FFprobe, then run backend/preflight.py.")
    if args.production and not (FRONTEND_DIR / ".next" / "BUILD_ID").is_file():
        raise SystemExit("Run npm --prefix frontend run build before --production.")
    if not shutil.which("npm"):
        raise SystemExit("Install Node.js 24 and npm first.")
    if not (FRONTEND_DIR / "node_modules").is_dir():
        raise SystemExit("Run npm ci --legacy-peer-deps in frontend/ first.")
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "shruti_backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
            "--no-access-log",
        ],
        cwd=ROOT / "backend",
        env=env,
    )
    next_cmd = [
        "npm",
        "run",
        "start" if args.production else "dev",
        "--",
        "--hostname",
        "127.0.0.1",
        "--port",
        "3000",
    ]
    if os.name == "nt":
        next_cmd = ["cmd", "/d", "/c", *next_cmd]
    front = None
    try:
        # Provider, SMTP and OAuth credentials belong to the API process only.
        frontend_env = {
            k: v
            for k, v in env.items()
            if not k.upper().startswith(
                ("SARVAM_", "SHRUTI_", "GITHUB_CLIENT_", "GOOGLE_CLIENT_")
            )
        }
        front = subprocess.Popen(next_cmd, cwd=FRONTEND_DIR, env=frontend_env)
        print(
            "Shruti: http://localhost:3000 (private API at 127.0.0.1:8000)", flush=True
        )
        while api.poll() is None and front.poll() is None:
            time.sleep(0.25)
        return api.returncode or front.returncode or 0
    except KeyboardInterrupt:
        return 0
    finally:
        for p in (front, api):
            if p is not None and p.poll() is None:
                p.terminate()
        for p in (front, api):
            if p is not None:
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()


if __name__ == "__main__":
    raise SystemExit(main())
