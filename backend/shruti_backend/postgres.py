"""PostgreSQL backend for the same Shruti services, without browser DB access.

The local SQLite implementation is unchanged. The compatibility boundary maps
only the application's known SQLite idioms and uses psycopg for value binding.
The dedicated private schema is installed by an operator, not at web startup.
"""
from __future__ import annotations

import io
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .db import Database
from .foundation.schema import SCHEMA_VERSION

# A bounded application-private bytea implementation of the two incremental
# SQLite BLOB tables. Asset metadata and bytes still commit transactionally.
MAX_BLOB = 4 * 1024 * 1024
BLOB_TABLES = {"library_media", "production_export_files"}
LOCK_ID = 1791130823
IDENT = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


def checked_schema(schema):
    if not IDENT.fullmatch(schema):
        raise ValueError("Invalid private PostgreSQL schema name.")
    return schema


def translate(sql, has_params=True):
    """Map fixed app-owned SQL only; never interpolate user-supplied values."""
    if sql.strip().upper() == "PRAGMA USER_VERSION":
        return "SELECT version FROM shruti_schema_version WHERE singleton=1"
    ignore = re.match(r"\s*INSERT OR IGNORE\b", sql, re.I)
    if ignore:
        sql = re.sub(r"\bINSERT OR IGNORE\b", "INSERT", sql, count=1, flags=re.I).rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    sql = sql.replace("json_extract(input,'$.share_with_story_reviewers')=1", "(input::jsonb->>'share_with_story_reviewers')::boolean IS TRUE")
    sql = sql.replace("json_extract(manifest,'$.segment_keys')", "(manifest::jsonb->'segment_keys')")
    sql = sql.replace("json_extract(?,'$.segment_keys')", "(?::jsonb->'segment_keys')")
    sql = sql.replace("strftime('%s','now')", "EXTRACT(EPOCH FROM CURRENT_TIMESTAMP)::bigint")
    sql = sql.replace("cast(strftime('%s',finished) AS INTEGER)", "EXTRACT(EPOCH FROM finished::timestamptz)::bigint")
    sql = sql.replace("max(1,coalesce(retry_after,60))", "greatest(1,coalesce(retry_after,60))")
    sql = re.sub(r"\browid\b", "shruti_order", sql)
    sql = sql.replace("parent IS ?", "parent IS NOT DISTINCT FROM ?")
    sql = re.sub(r"zeroblob\((\?|[0-9]+)\)", r"decode(repeat('00',\1), 'hex')", sql)
    sql = re.sub(r"\binstr\(", "strpos(", sql)
    sql = sql.replace("sqlite_master", "(SELECT table_name AS name, 'table' AS type FROM information_schema.tables WHERE table_schema=current_schema()) AS sqlite_master")
    if re.search(r"\bINSERT INTO (library_media|production_export_files)\s*\(", sql, re.I):
        sql += " RETURNING id"
    # Quoted SQL literals/identifiers are preserved; only standalone qmarks are
    # placeholders. psycopg ClientCursor safely binds every supplied value.
    if has_params:
        tokens = re.split(r"('(?:''|[^'])*'|\"(?:\"\"|[^\"])*\")", sql)
        for i, token in enumerate(tokens):
            tokens[i] = token.replace("%", "%%") if i % 2 else token.replace("%", "%%").replace("?", "%s")
        sql = "".join(tokens)
    return sql


class Row:
    """Behaves like sqlite3.Row (sequence plus name lookup / keys)."""
    def __init__(self, names, values):
        visible = [(k, v) for k, v in zip(names, values) if k != "shruti_order"]
        self._names = [k for k, _ in visible]
        self._values = tuple(v for _, v in visible)

    def keys(self):
        return self._names

    def __getitem__(self, key):
        if isinstance(key, str):
            return self._values[self._names.index(key)]
        return self._values[key]

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)


class Cursor:
    def __init__(self, cursor, auto_id=False):
        self.cursor = cursor
        self.rowcount = cursor.rowcount
        self.names = [column.name for column in cursor.description] if cursor.description else []
        self.lastrowid = cursor.fetchone()[0] if auto_id else None

    def fetchone(self):
        row = self.cursor.fetchone()
        return None if row is None else Row(self.names, row)

    def fetchall(self):
        return [Row(self.names, values) for values in self.cursor.fetchall()]

    def __iter__(self):
        for values in self.cursor:
            yield Row(self.names, values)


class PostgresBlob:
    def __init__(self, connection, table, rowid, readonly):
        if table not in BLOB_TABLES or not isinstance(rowid, int):
            raise ValueError("Invalid private BLOB reference.")
        self.connection, self.table, self.rowid, self.readonly = connection, table, rowid, readonly
        found = connection.raw.execute(f"SELECT octet_length(bytes) FROM {table} WHERE id=%s", (rowid,)).fetchone()
        if not found or found[0] > MAX_BLOB:
            raise ValueError("Stored BLOB unavailable or exceeds the hosted limit.")
        self.size, self.position, self.closed = found[0], 0, False
        self.buffer = None if readonly else bytearray(self.size)

    def read(self, length=-1):
        if self.closed:
            raise ValueError("BLOB is closed.")
        requested = self.size - self.position if length < 0 else min(length, self.size - self.position)
        if requested <= 0:
            return b""
        if self.buffer is not None:
            data = bytes(self.buffer[self.position:self.position+requested])
        else:
            data = self.connection.raw.execute(
                f"SELECT substring(bytes FROM %s FOR %s) FROM {self.table} WHERE id=%s",
                (self.position + 1, requested, self.rowid),
            ).fetchone()[0]
        self.position += len(data)
        return data

    def write(self, data):
        if self.closed or self.readonly or self.buffer is None or self.position + len(data) > self.size:
            raise ValueError("Invalid BLOB write.")
        self.buffer[self.position:self.position+len(data)] = data
        self.position += len(data)

    def seek(self, offset, whence=io.SEEK_SET):
        position = offset if whence == io.SEEK_SET else (self.position if whence == io.SEEK_CUR else self.size) + offset
        if not 0 <= position <= self.size:
            raise ValueError("BLOB seek outside bounds.")
        self.position = position

    def tell(self):
        return self.position

    def __len__(self):
        return self.size

    def close(self):
        if not self.closed:
            self.closed = True
            if self.buffer is not None:
                self.connection.raw.execute(f"UPDATE {self.table} SET bytes=%s WHERE id=%s", (bytes(self.buffer), self.rowid))
                self.buffer = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        if exc_type is not None:
            self.buffer = None
        self.close()


class Connection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, args=()):
        import psycopg
        # All explicit BEGIN statements from the shared API are already
        # represented by the PostgreSQL transaction opened at checkout.
        if sql.strip().upper() in ("BEGIN", "BEGIN IMMEDIATE"):
            return None
        native = translate(sql, bool(args))
        if "zeroblob(?)" in sql and args and int(args[-1]) > MAX_BLOB:
            from fastapi import HTTPException
            raise HTTPException(413, "Output exceeds the hosted media limit.")
        auto_id = bool(re.search(r"\bINSERT INTO (library_media|production_export_files)\s*\(", native, re.I))
        try:
            cur = self.raw.execute(native, tuple(args) if args else None, prepare=False)
            return Cursor(cur, auto_id)
        except psycopg.IntegrityError as exc:
            # Shared service exception handlers already map uniqueness/FK
            # failures to their existing safe HTTP contracts.
            raise sqlite3.IntegrityError("Database integrity constraint failed.") from exc

    def blobopen(self, table, column, rowid, readonly=False):
        if column != "bytes":
            raise ValueError("Invalid BLOB column.")
        return PostgresBlob(self, table, rowid, readonly)

    def close(self):
        self.raw.close()

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()


class PostgresDatabase(Database):
    """Private schema adapter with SQLite-equivalent single-writer semantics."""
    backend = "postgresql"

    def __init__(self, dsn, schema="shruti_private", *, ssl_required=True, max_bytes=256 * 1024 * 1024):
        self.dsn, self.schema = dsn, checked_schema(schema)
        self.ssl_required, self.max_bytes = ssl_required, max_bytes
        # Legacy research code keys process-local jobs by path. Hosted live
        # operations are always disabled, so no real file is accessed.
        self.path = Path("/__shruti_postgres__") / self.schema
        with self.connect() as c:
            if c.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                raise RuntimeError("Hosted database migration version mismatch.")

    def session(self, token, require_otp=False, *, allow_guest=False):
        from .db import digest
        import time
        if not token or len(token) > 100:
            return None
        with self.connect() as c:
            row = c.execute(
                """SELECT u.id,u.name,u.email,u.github_id FROM sessions s JOIN users u ON u.id=s.owner
                   WHERE s.digest=? AND s.expires>? AND
                   (?=0 OR EXISTS(SELECT 1 FROM auth_otp_sessions o WHERE o.digest=s.digest)
                    OR (?=1 AND EXISTS(SELECT 1 FROM hosted_guest_sessions g WHERE g.digest=s.digest)))""",
                (digest(token),int(time.time()),int(require_otp),int(allow_guest)),
            ).fetchone()
        return dict(row) if row else None

    def open_connection(self, *, write=False):
        import psycopg
        from psycopg import ClientCursor, sql
        # Client-side binding supports nullable parameters without implicit
        # typing and does not use server prepared statements (Supavisor safe).
        options = {"connect_timeout": 8, "cursor_factory": ClientCursor, "prepare_threshold": None}
        if self.ssl_required:
            options["sslmode"] = "verify-full"
            from psycopg.conninfo import conninfo_to_dict
            hosts = conninfo_to_dict(self.dsn).get("host", "").split(",")
            # Supabase offers a provider-specific public root in its Database
            # SSL settings. Keep hostname verification; never downgrade TLS.
            is_supabase = bool(hosts) and all(
                host.endswith(".pooler.supabase.com") or host.endswith(".supabase.co")
                for host in hosts
            )
            options["sslrootcert"] = str(Path(__file__).with_name("supabase-root-ca.crt")) if is_supabase else "system"
        raw = psycopg.connect(self.dsn, **options)
        try:
            if not write:
                raw.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            raw.execute(sql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(sql.Identifier(self.schema)))
            raw.execute("SET LOCAL statement_timeout = '30s'")
            raw.execute("SET LOCAL lock_timeout = '10s'")
            if write:
                # Preserve read-validate-write and atomic quota checks across
                # concurrent server instances, matching SQLite BEGIN IMMEDIATE.
                raw.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
                volume = raw.execute(
                    """SELECT coalesce(sum(pg_total_relation_size(c.oid)),0)
                       FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                       WHERE n.nspname=%s AND c.relkind='r'""",
                    (self.schema,),
                ).fetchone()[0]
                if volume >= self.max_bytes:
                    from fastapi import HTTPException
                    raise HTTPException(507, "Hosted demo storage budget reached.")
            return Connection(raw)
        except BaseException:
            raw.close()
            raise

    @contextmanager
    def connect(self, write=False):
        conn = self.open_connection(write=write)
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()
