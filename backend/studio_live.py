"""Interactive, loopback-only Voice Studio launch using process-memory secrets.

Does not make a provider request or verify the provider credit balance.
The operator must independently confirm free credits and no billing liability.
"""

import getpass
import os
import sys
import warnings
from pathlib import Path

from launch import main as launch
from shruti_backend.config import Settings
from shruti_backend.db import Database
from shruti_backend.foundation.capabilities import LANGUAGES
from shruti_backend.foundation.jobs import reserved_calls


def hidden(label):
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(label).strip()
        except (getpass.GetPassWarning, EOFError):
            raise SystemExit(
                "A real local terminal with hidden input is required."
            ) from None


def configured_or_hidden(value, label):
    """Reuse server-side configuration without logging or re-entering a secret."""
    return value.strip() if value and value.strip() else hidden(label)


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Run in your own interactive terminal.")
    os.environ.setdefault(
        "SHRUTI_DATABASE",
        str(Path(__file__).resolve().parents[1] / "private" / "shruti.sqlite3"),
    )
    settings = Settings.load()
    if settings.origin != "http://localhost:3000":
        raise SystemExit("Use the default loopback origin for this private launch.")
    owner = input("Existing local Shruti account email: ").strip().lower()
    if not owner or "@" not in owner:
        raise SystemExit("An existing local account is required.")
    if not settings.database.exists():
        raise SystemExit("Start Shruti normally and create your local account first.")
    db = Database(settings.database)
    with db.connect() as c:
        user = c.execute("SELECT id FROM users WHERE email=?", (owner,)).fetchone()
        prior = reserved_calls(c)
        pending = c.execute(
            "SELECT count(*) FROM shared_jobs WHERE status IN ('queued','running','cancellation_requested')"
        ).fetchone()[0]
    if pending:
        raise SystemExit(
            "Resolve or cancel existing pending provider jobs before starting the two-request validation session."
        )
    if not user:
        raise SystemExit("Local account not found.")
    print("Check your actual Sarvam credit balance and billing settings first.")
    print(f"Existing local lifetime request reservations: {prior}.")
    print(
        "This launch permits at most TWO additional reservations. They are not a monetary cap."
    )
    if (
        input(
            "Confirmed enough free credits for two short speech requests and no billing liability? Type FREE: "
        ).strip()
        != "FREE"
    ):
        raise SystemExit("Live provider stays disabled.")
    if prior + 2 > 100:
        raise SystemExit("Local request reservation limit reached.")
    key = configured_or_hidden(settings.provider_key, "Sarvam API key (hidden): ")
    model = configured_or_hidden(
        settings.preview_model,
        "Exact private preview model from organizer guide (hidden): ",
    )
    voice = configured_or_hidden(
        settings.preview_voice, "First actual supported speaker ID (hidden): "
    )
    voice2 = configured_or_hidden(
        settings.preview_voice_two, "Second distinct actual supported speaker ID (hidden): "
    )
    lang = input("First speaker's supported language code (e.g. hi-IN): ").strip()
    lang2 = input("Second speaker's supported language code: ").strip()
    if (
        not key
        or not model
        or not voice
        or not voice2
        or voice == voice2
        or lang not in LANGUAGES
        or lang2 not in LANGUAGES
    ):
        raise SystemExit(
            "Two distinct actual speaker IDs and their supported language codes are required."
        )
    os.environ.update(
        {
            "SHRUTI_APP_ORIGIN": "http://localhost:3000",
            "SHRUTI_LOCAL_AUTH": "1",
            "SHRUTI_ENABLE_LIVE": "1",
            "SHRUTI_LIVE_OWNER": "account:" + user[0],
            "SHRUTI_FOUNDATION_ENABLE": "1",
            "SHRUTI_FOUNDATION_FREE_CREDITS_CONFIRMED": "1",
            "SHRUTI_FOUNDATION_MAX_REQUESTS": str(prior + 2),
            "SHRUTI_MAX_TTS_CALLS": "0",
            "SHRUTI_MAX_ASR_CALLS": "0",
            "SARVAM_API_KEY": key,
            "SARVAM_TTS_MODEL": model,
            "SARVAM_TTS_VOICE": voice,
            "SARVAM_TTS_VOICE_TWO": voice2,
            "SARVAM_TTS_VOICE_LANGUAGE": lang,
            "SARVAM_TTS_VOICE_TWO_LANGUAGE": lang2,
        }
    )
    sys.argv = [sys.argv[0], "--local-account"]
    print(
        "Private configuration prepared; no request has been made. Open Voice Studio and review the exact plan."
    )
    return launch()


if __name__ == "__main__":
    raise SystemExit(main())
