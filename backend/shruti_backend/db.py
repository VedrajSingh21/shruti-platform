"""Bounded local database, per-user access enforced in every query."""

import hashlib
import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime

from .audio_library.schema import AUDIO_LIBRARY_SCHEMA
from .audio_refinement.schema import AUDIO_REFINEMENT_SCHEMA
from .comparison_lab.schema import COMPARISON_LAB_SCHEMA
from .beta_lab.schema import BETA_LAB_SCHEMA
from .editorial_agent.schema import EDITORIAL_AGENT_SCHEMA
from .production_exports.schema import PRODUCTION_EXPORTS_SCHEMA
from .foundation.schema import FOUNDATION_SCHEMA, SCHEMA_VERSION
from .newsroom.editions_schema import EDITIONS_SCHEMA
from .newsroom.ingestion_schema import INGESTION_SCHEMA
from .newsroom.intelligence_schema import INTELLIGENCE_SCHEMA
from .newsroom.schema import NEWSROOM_SCHEMA
from .speech_atlas.schema import SPEECH_ATLAS_SCHEMA
from .speech_verification.schema import SPEECH_VERIFICATION_SCHEMA
from .studio.schema import STUDIO_SCHEMA
from .transcription.schema import TRANSCRIPTION_SCHEMA
from .voice_anatomy.schema import VOICE_ANATOMY_SCHEMA
from .voice_profiles.schema import VOICE_PROFILES_SCHEMA

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email TEXT UNIQUE, name TEXT NOT NULL,
    password TEXT, github_id TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS sessions(digest TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
    expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS oauth_states(digest TEXT PRIMARY KEY, verifier TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS login_attempts(key TEXT PRIMARY KEY, count INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
    name TEXT NOT NULL, category TEXT NOT NULL, language TEXT NOT NULL, license TEXT NOT NULL,
    created TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, UNIQUE(owner,name));
CREATE TABLE IF NOT EXISTS audio(id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
    dataset TEXT REFERENCES datasets(id), digest TEXT NOT NULL, wav BLOB NOT NULL,
    report TEXT NOT NULL, measurement TEXT NOT NULL, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS audio_owner ON audio(owner);
CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
    report TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS experiments(id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL, report TEXT NOT NULL, input TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS provider_reservations(id TEXT PRIMARY KEY, owner TEXT NOT NULL, experiment TEXT NOT NULL UNIQUE,
    tts INTEGER NOT NULL, asr INTEGER NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
    audio_id TEXT NOT NULL REFERENCES audio(id), region_id TEXT NOT NULL, status TEXT NOT NULL,
    created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS dataset_owner ON datasets(owner);
CREATE INDEX IF NOT EXISTS experiment_owner ON experiments(owner);
CREATE TABLE IF NOT EXISTS research_runs(
    id TEXT PRIMARY KEY, experiment TEXT NOT NULL REFERENCES experiments(id), owner TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK(role IN ('baseline','variant')), ordinal INTEGER NOT NULL,
    settings_digest TEXT NOT NULL, stage TEXT NOT NULL, sample_id TEXT REFERENCES audio(id),
    audio_digest TEXT, transcript TEXT, tts_receipt TEXT, asr_receipt TEXT,
    automated_screen TEXT, failure TEXT, created TEXT NOT NULL, updated TEXT NOT NULL,
    UNIQUE(experiment,role));
CREATE TABLE IF NOT EXISTS listening_invites(
    id TEXT PRIMARY KEY, experiment TEXT NOT NULL UNIQUE REFERENCES experiments(id),
    owner TEXT NOT NULL REFERENCES users(id), token_digest TEXT NOT NULL UNIQUE,
    reviewer TEXT REFERENCES users(id), expires INTEGER NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS listening_trials(
    id TEXT PRIMARY KEY, invite TEXT NOT NULL REFERENCES listening_invites(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL REFERENCES research_runs(id),
    sequence INTEGER NOT NULL, served_at TEXT, heard TEXT, heard_at TEXT, judgment TEXT, judged_at TEXT,
    UNIQUE(invite,sequence), UNIQUE(invite,run_id));
CREATE INDEX IF NOT EXISTS research_owner ON research_runs(owner,experiment);
CREATE TABLE IF NOT EXISTS confirmation_links(
    experiment TEXT PRIMARY KEY REFERENCES experiments(id),
    root TEXT NOT NULL REFERENCES experiments(id), idx INTEGER NOT NULL CHECK(idx BETWEEN 1 AND 5),
    UNIQUE(root,idx));
CREATE TABLE IF NOT EXISTS dataset_revisions(
    id TEXT PRIMARY KEY, dataset TEXT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    owner TEXT NOT NULL REFERENCES users(id), version INTEGER NOT NULL,
    manifest TEXT NOT NULL, manifest_digest TEXT NOT NULL, created TEXT NOT NULL,
    UNIQUE(dataset,version));

CREATE TABLE IF NOT EXISTS agent_runs(
    id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), goal TEXT, status TEXT NOT NULL,
    result TEXT NOT NULL, result_digest TEXT NOT NULL, created TEXT NOT NULL,
    applied_experiment TEXT, applied_at TEXT);
CREATE INDEX IF NOT EXISTS agent_owner ON agent_runs(owner,created);
CREATE TABLE IF NOT EXISTS projects(
    id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
    name TEXT NOT NULL, description TEXT NOT NULL, created TEXT NOT NULL,
    updated TEXT NOT NULL, UNIQUE(owner,name), UNIQUE(id,owner));
CREATE TABLE IF NOT EXISTS project_resources(
    project TEXT NOT NULL, owner TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('dataset','profile','experiment','audio')),
    resource TEXT NOT NULL, created TEXT NOT NULL,
    PRIMARY KEY(project,kind,resource),
    FOREIGN KEY(project,owner) REFERENCES projects(id,owner) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS project_owner ON projects(owner,updated,id);
CREATE INDEX IF NOT EXISTS project_resource_lookup ON project_resources(owner,kind,resource);
CREATE TRIGGER IF NOT EXISTS project_dataset_delete AFTER DELETE ON datasets BEGIN
    DELETE FROM project_resources WHERE owner=OLD.owner AND kind='dataset' AND resource=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS project_profile_delete AFTER DELETE ON profiles BEGIN
    DELETE FROM project_resources WHERE owner=OLD.owner AND kind='profile' AND resource=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS project_experiment_delete AFTER DELETE ON experiments BEGIN
    DELETE FROM project_resources WHERE owner=OLD.owner AND kind='experiment' AND resource=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS project_audio_delete AFTER DELETE ON audio BEGIN
    DELETE FROM project_resources WHERE owner=OLD.owner AND kind='audio' AND resource=OLD.id;
END;
CREATE TABLE IF NOT EXISTS jobs(
    id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL CHECK(kind IN ('dataset_validation')),
    payload TEXT NOT NULL, request_hash TEXT NOT NULL, idempotency_key TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('queued','running','succeeded','failed','cancelled')),
    attempts INTEGER NOT NULL DEFAULT 0, lease_token TEXT, lease_until INTEGER,
    result TEXT, error TEXT, created TEXT NOT NULL, updated TEXT NOT NULL,
    UNIQUE(owner,idempotency_key));
CREATE INDEX IF NOT EXISTS job_claim ON jobs(state,lease_until,created,id);
CREATE INDEX IF NOT EXISTS job_owner ON jobs(owner,created,id);
CREATE TABLE IF NOT EXISTS auth_google_identities(
    subject TEXT PRIMARY KEY, owner TEXT NOT NULL UNIQUE REFERENCES users(id));
CREATE TABLE IF NOT EXISTS auth_google_states(
    digest TEXT PRIMARY KEY, verifier TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS auth_verified_emails(
    owner TEXT PRIMARY KEY REFERENCES users(id), verified_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS auth_otp_challenges(
    digest TEXT PRIMARY KEY, code_digest TEXT NOT NULL, kind TEXT NOT NULL,
    owner TEXT REFERENCES users(id), email TEXT NOT NULL, name TEXT,
    password_hash TEXT, expires INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS auth_otp_expiry ON auth_otp_challenges(expires);
CREATE TABLE IF NOT EXISTS auth_otp_sessions(
    digest TEXT PRIMARY KEY REFERENCES sessions(digest) ON DELETE CASCADE);


"""


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def ident():
    return uuid.uuid4().hex


def digest(data):
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def dumps(obj):
    return json.dumps(
        obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False, sort_keys=True
    )


class Database:
    backend = "sqlite"

    def __init__(self, path):
        self.path = path
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # SQLite inherits permissions from the database when creating journal/WAL
        # files. Explicitly create a new private file; do not chmod existing
        # operator-managed databases or their parent directories.
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            version = c.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError("Database belongs to a newer Shruti version.")
            c.executescript(
                "BEGIN IMMEDIATE;\n"
                + SCHEMA
                + NEWSROOM_SCHEMA
                + FOUNDATION_SCHEMA
                + AUDIO_LIBRARY_SCHEMA
                + STUDIO_SCHEMA
                + TRANSCRIPTION_SCHEMA
                + INGESTION_SCHEMA
                + INTELLIGENCE_SCHEMA
                + EDITIONS_SCHEMA
                + VOICE_ANATOMY_SCHEMA
                + COMPARISON_LAB_SCHEMA
                + AUDIO_REFINEMENT_SCHEMA
                + SPEECH_VERIFICATION_SCHEMA
                + VOICE_PROFILES_SCHEMA
                + SPEECH_ATLAS_SCHEMA
                + BETA_LAB_SCHEMA
                + EDITORIAL_AGENT_SCHEMA
                + PRODUCTION_EXPORTS_SCHEMA
            )
            if "served_at" not in {
                r["name"] for r in c.execute("PRAGMA table_info(listening_trials)")
            }:
                c.execute("ALTER TABLE listening_trials ADD COLUMN served_at TEXT")
            # Preserve every idempotency key from older releases.
            c.execute("""INSERT OR IGNORE INTO shared_job_keys(workspace,owner,idempotency_key,job,fingerprint,created)
                       SELECT workspace,owner,idempotency_key,id,fingerprint,created FROM shared_jobs""")
            c.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def open_connection(self, *, write=False):
        conn = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @contextmanager
    def connect(self, write=False):
        conn = self.open_connection(write=write)
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def session(self, token, require_otp=False):
        if not token or len(token) > 100:
            return None
        with self.connect() as c:
            row = c.execute(
                "SELECT u.id,u.name,u.email,u.github_id FROM sessions s JOIN users u ON u.id=s.owner WHERE s.digest=? AND s.expires>? AND (?=0 OR EXISTS(SELECT 1 FROM auth_otp_sessions o WHERE o.digest=s.digest))",
                (digest(token), int(time.time()), require_otp),
            ).fetchone()
        return dict(row) if row else None
