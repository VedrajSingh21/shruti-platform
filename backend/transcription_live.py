"""Start a bounded private Saaras validation session with hidden local input."""

import os
import re
import sys
from pathlib import Path

from launch import main as launch
from shruti_backend.config import Settings
from shruti_backend.db import Database
from shruti_backend.foundation.jobs import reserved_calls
from shruti_backend.transcription.batch import HOST_PATTERN
from studio_live import configured_or_hidden, hidden


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Run in your own interactive terminal.")
    os.environ.setdefault(
        "SHRUTI_DATABASE",
        str(Path(__file__).resolve().parents[1] / "private" / "shruti.sqlite3"),
    )
    settings = Settings.load()
    if settings.origin != "http://localhost:3000" or not settings.database.exists():
        raise SystemExit("Start Shruti locally and create a local account first.")
    email = input("Existing local Shruti account email: ").strip().lower()
    db = Database(settings.database)
    with db.connect() as c:
        owner = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        old = reserved_calls(c)
        pending = c.execute(
            "SELECT count(*) FROM shared_jobs WHERE status IN ('queued','running','cancellation_requested')"
        ).fetchone()[0]
    if not owner or pending:
        raise SystemExit(
            "Use an existing local account and resolve/cancel pending provider jobs first."
        )
    if old >= 100:
        raise SystemExit("Lifetime local request cap reached.")
    print(
        "Default: one additional local request reservation. Confirm sufficient free credits and no billing liability for the specific duration and operation in your actual Sarvam account."
    )
    count = input("Additional request reservation limit (1–40; blank=1): ").strip()
    try:
        limit = int(count or "1")
    except ValueError:
        raise SystemExit("Invalid number.") from None
    if not 1 <= limit <= 40 or old + limit > 100:
        raise SystemExit("Invalid reservation limit.")
    if (
        input(
            "Verified enough free credits and no billing liability? Type FREE: "
        ).strip()
        != "FREE"
    ):
        raise SystemExit("Live provider remains disabled.")
    key = configured_or_hidden(settings.provider_key, "Sarvam API key (hidden): ")
    if not key:
        raise SystemExit("Missing key.")
    host = ""
    batch = False
    if (
        input(
            "Enable optional batch/diarization? Type BATCH only if you've independently confirmed its separate free-credit eligibility and no billing risk: "
        ).strip()
        == "BATCH"
    ):
        host = hidden("Exact provider-confirmed Azure_V1 storage hostname (hidden): ")
        if host == "example.blob.core.windows.net" or not re.fullmatch(
            HOST_PATTERN, host
        ):
            raise SystemExit(
                "A verified exact Azure Blob hostname is required; example placeholders are not valid configuration."
            )
        batch = True
    os.environ.update(
        {
            "SHRUTI_APP_ORIGIN": "http://localhost:3000",
            "SHRUTI_LOCAL_AUTH": "1",
            "SHRUTI_ENABLE_LIVE": "1",
            "SHRUTI_LIVE_OWNER": "account:" + owner[0],
            "SHRUTI_FOUNDATION_ENABLE": "1",
            "SHRUTI_FOUNDATION_FREE_CREDITS_CONFIRMED": "1",
            "SHRUTI_FOUNDATION_MAX_REQUESTS": str(old + limit),
            "SHRUTI_MAX_TTS_CALLS": "0",
            "SHRUTI_MAX_ASR_CALLS": "0",
            "SARVAM_API_KEY": key,
            "SHRUTI_ASR_BATCH_STORAGE_HOST": host,
            "SHRUTI_ASR_BATCH_FREE_CREDITS_CONFIRMED": "1" if batch else "0",
        }
    )
    sys.argv = [sys.argv[0], "--local-account"]
    print(
        "Configuration prepared, no request made. Review the exact transcription plan in the browser."
    )
    return launch()


if __name__ == "__main__":
    raise SystemExit(main())
