"""Bounded local database, per-user access enforced in every query."""

import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime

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
    def __init__(self, path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            c.execute("PRAGMA user_version=1")

    @contextmanager
    def connect(self, write=False):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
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

    def session(self, token):
        if not token or len(token) > 100:
            return None
        with self.connect() as c:
            row = c.execute(
                "SELECT u.id,u.name,u.email,u.github_id FROM sessions s JOIN users u ON u.id=s.owner WHERE s.digest=? AND s.expires>?",
                (digest(token), int(time.time())),
            ).fetchone()
        return dict(row) if row else None
