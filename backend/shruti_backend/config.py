"""Runtime settings; credentials never leave the server."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[2]
LIVE_OPERATIONS = ("speech_generation", "speech_recognition", "translation", "llm_reasoning", "document_processing")


def selected_operations(raw: str) -> tuple[str, ...]:
    if not raw.strip():
        return LIVE_OPERATIONS
    values = tuple(dict.fromkeys(x.strip() for x in raw.split(",") if x.strip()))
    if not values or any(x not in LIVE_OPERATIONS for x in values):
        raise ValueError("SHRUTI_FOUNDATION_OPERATIONS must contain known operation names.")
    return values


def load_dotenv(env_path: Path | None = None) -> None:
    """Load key=value pairs from a local .env file without overriding existing env vars."""
    if env_path is None and os.environ.get("SHRUTI_SKIP_DOTENV") == "1":
        return
    target = env_path if env_path is not None else REPO_ROOT / ".env"
    if not target.is_file():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        os.environ.setdefault(key, value)


def integer_env(name, default, low, high):
    try:
        return max(low, min(high, int(os.getenv(name, str(default)))))
    except ValueError:
        raise ValueError(f"{name} must be an integer") from None


@dataclass(frozen=True)
class Settings:
    database: Path
    origin: str
    github_id: str
    github_secret: str = field(repr=False)
    local_auth: bool
    live_owner: str
    live_enabled: bool
    tts_cap: int
    asr_cap: int
    google_id: str = ""
    google_secret: str = field(default="", repr=False)
    email_auth: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = field(default="", repr=False)
    smtp_from: str = ""
    smtp_ssl: bool = False

    foundation_enabled: bool = False
    foundation_free_credits: bool = False
    foundation_call_cap: int = 0
    provider_key: str = field(default="", repr=False)
    preview_model: str = field(default="", repr=False)
    preview_voice: str = field(default="", repr=False)
    audio_upload_mib: int = 64
    audio_max_seconds: int = 1200
    audio_storage_mib: int = 1024
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    preview_voice_two: str = field(default="", repr=False)
    preview_voice_language: str = "hi-IN"
    preview_voice_two_language: str = "hi-IN"
    asr_batch_storage_host: str = field(default="", repr=False)
    asr_batch_free_credits: bool = False
    foundation_operations: tuple[str, ...] = LIVE_OPERATIONS
    postgres_dsn: str = field(default="", repr=False)
    postgres_schema: str = "shruti_private"
    hosted_guest_code: str = field(default="", repr=False)
    hosted_guest_limit: int = 20
    hosted_public_preview: bool = False
    hosted_verified_accounts: bool = False
    hosted_verified_email_allowlist: tuple[str, ...] = field(default=(), repr=False)

    @property
    def hosted_guest_enabled(self):
        return bool(self.postgres_dsn and self.secure_cookie and len(self.hosted_guest_code) >= 24)

    @property
    def hosted_preview_enabled(self):
        return self.hosted and self.hosted_public_preview

    @property
    def hosted(self):
        return bool(self.postgres_dsn and self.secure_cookie)

    @classmethod
    def load(cls, env_path: Path | None = None):
        load_dotenv(env_path)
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
            integer_env("SHRUTI_MAX_TTS_CALLS", 2, 0, 20),
            integer_env("SHRUTI_MAX_ASR_CALLS", 2, 0, 20),
            os.getenv("GOOGLE_CLIENT_ID", ""),
            os.getenv("GOOGLE_CLIENT_SECRET", ""),
            os.getenv("SHRUTI_EMAIL_AUTH", "0") == "1",
            os.getenv("SHRUTI_SMTP_HOST", ""),
            integer_env("SHRUTI_SMTP_PORT", 587, 1, 65535),
            os.getenv("SHRUTI_SMTP_USER", ""),
            os.getenv("SHRUTI_SMTP_PASSWORD", ""),
            os.getenv("SHRUTI_SMTP_FROM", ""),
            os.getenv("SHRUTI_SMTP_SSL", "0") == "1",
            local and os.getenv("SHRUTI_FOUNDATION_ENABLE", "0") == "1",
            os.getenv("SHRUTI_FOUNDATION_FREE_CREDITS_CONFIRMED", "0") == "1",
            integer_env("SHRUTI_FOUNDATION_MAX_REQUESTS", 0, 0, 100),
            os.getenv("SARVAM_API_KEY", "").strip(),
            os.getenv("SARVAM_TTS_MODEL", "").strip(),
            os.getenv("SARVAM_TTS_VOICE", "").strip(),
            integer_env("SHRUTI_AUDIO_UPLOAD_MIB", 64, 1, 256),
            integer_env("SHRUTI_AUDIO_MAX_SECONDS", 1200, 1, 3600),
            integer_env("SHRUTI_AUDIO_STORAGE_MIB", 1024, 16, 4096),
            os.getenv("SHRUTI_FFMPEG", "ffmpeg"),
            os.getenv("SHRUTI_FFPROBE", "ffprobe"),
            os.getenv("SARVAM_TTS_VOICE_TWO", "").strip(),
            os.getenv("SARVAM_TTS_VOICE_LANGUAGE", "hi-IN").strip(),
            os.getenv("SARVAM_TTS_VOICE_TWO_LANGUAGE", "hi-IN").strip(),
            os.getenv("SHRUTI_ASR_BATCH_STORAGE_HOST", "").strip(),
            os.getenv("SHRUTI_ASR_BATCH_FREE_CREDITS_CONFIRMED", "0") == "1",
            selected_operations(os.getenv("SHRUTI_FOUNDATION_OPERATIONS", "")),
            os.getenv("SHRUTI_POSTGRES_DSN", "").strip(),
            os.getenv("SHRUTI_POSTGRES_SCHEMA", "shruti_private"),
            os.getenv("SHRUTI_HOSTED_GUEST_CODE", ""),
            integer_env("SHRUTI_HOSTED_GUEST_LIMIT", 20, 1, 30),
            os.getenv("SHRUTI_HOSTED_PUBLIC_PREVIEW", "0") == "1",
            os.getenv("SHRUTI_HOSTED_VERIFIED_ACCOUNTS", "0") == "1",
            tuple(dict.fromkeys(x.strip().lower() for x in os.getenv("SHRUTI_HOSTED_VERIFIED_EMAILS", "").split(",") if x.strip())),
        )

    @property
    def secure_cookie(self):
        return self.origin.startswith("https://")

    @property
    def email_configured(self):
        return self.email_auth and self.smtp_configured

    @property
    def smtp_configured(self):
        return bool(
            self.smtp_host and self.smtp_from and self.smtp_user and self.smtp_password
        )

    @property
    def development_auth(self):
        return (
            self.local_auth
            and not self.email_auth
            and not self.smtp_configured
            and urlsplit(self.origin).hostname in ("localhost", "127.0.0.1", "::1")
        )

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


def foundation_ready(settings: Settings, user: dict) -> bool:
    return bool(
        settings.foundation_enabled
        and settings.foundation_free_credits
        and settings.foundation_call_cap > 0
        and settings.provider_key
        and live_owner_matches(settings, user)
    )


def legacy_credentials(settings: Settings):
    # Existing reviewed research flows allow process-environment overrides at
    # request time; all credentials are still server-side. Shared jobs use the
    # immutable startup snapshot and pin the private configuration digest.
    return (
        os.getenv("SARVAM_API_KEY", settings.provider_key).strip(),
        os.getenv("SARVAM_TTS_MODEL", settings.preview_model).strip(),
        os.getenv("SARVAM_TTS_VOICE", settings.preview_voice).strip(),
    )
