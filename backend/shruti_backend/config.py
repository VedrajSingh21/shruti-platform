"""Runtime settings; credentials never leave the server."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    database: Path
    origin: str
    github_id: str
    github_secret: str
    local_auth: bool
    live_owner: str
    live_enabled: bool
    tts_cap: int
    asr_cap: int
    google_id: str = ""
    google_secret: str = ""
    email_auth: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_ssl: bool = False

    @classmethod
    def load(cls):
        origin = os.environ.get("SHRUTI_APP_ORIGIN", "http://localhost:3000").rstrip(
            "/"
        )
        url = urlsplit(origin)
        local = url.hostname in ("localhost", "127.0.0.1", "::1")
        if (
            url.scheme not in ("http", "https")
            or not url.hostname
            or url.path
            or url.query
            or url.fragment
            or url.username
        ):
            raise ValueError("SHRUTI_APP_ORIGIN must be an exact HTTP(S) origin")
        if not local and url.scheme != "https":
            raise ValueError("A non-local origin must use HTTPS")
        return cls(
            Path(os.environ.get("SHRUTI_DATABASE", "private/shruti.sqlite3")),
            origin,
            os.getenv("GITHUB_CLIENT_ID", ""),
            os.getenv("GITHUB_CLIENT_SECRET", ""),
            local and os.getenv("SHRUTI_LOCAL_AUTH", "0") == "1",
            os.getenv("SHRUTI_LIVE_OWNER", ""),
            local and os.getenv("SHRUTI_ENABLE_LIVE", "0") == "1",
            max(0, min(20, int(os.getenv("SHRUTI_MAX_TTS_CALLS", "2")))),
            max(0, min(20, int(os.getenv("SHRUTI_MAX_ASR_CALLS", "2")))),
            os.getenv("GOOGLE_CLIENT_ID", ""),
            os.getenv("GOOGLE_CLIENT_SECRET", ""),
            os.getenv("SHRUTI_EMAIL_AUTH", "0") == "1",
            os.getenv("SHRUTI_SMTP_HOST", ""),
            int(os.getenv("SHRUTI_SMTP_PORT", "587")),
            os.getenv("SHRUTI_SMTP_USER", ""),
            os.getenv("SHRUTI_SMTP_PASSWORD", ""),
            os.getenv("SHRUTI_SMTP_FROM", ""),
            os.getenv("SHRUTI_SMTP_SSL", "0") == "1",
        )

    @property
    def secure_cookie(self):
        return self.origin.startswith("https://")

    @property
    def email_configured(self):
        return self.email_auth and self.smtp_configured

    @property
    def smtp_configured(self):
        return bool(self.smtp_host and self.smtp_from and self.smtp_user and self.smtp_password)

    @property
    def development_auth(self):
        return self.local_auth and not self.email_auth and not self.smtp_configured and urlsplit(self.origin).hostname in ("localhost", "127.0.0.1", "::1")

    @property
    def google_configured(self):
        return bool(self.google_id and self.google_secret)


def live_owner_matches(settings: Settings, user: dict) -> bool:
    """Bind live provider calls to one actual account, never a null email alias."""
    if not settings.live_enabled or not settings.live_owner:
        return False
    identities = set()
    if user.get("id"):
        identities.add("account:" + str(user["id"]))
    if user.get("github_id"):
        identities.add("github:" + str(user["github_id"]))
    if user.get("email"):
        identities.add("local:" + str(user["email"]))
    return settings.live_owner in identities
