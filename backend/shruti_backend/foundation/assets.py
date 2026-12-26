"""Opaque, versioned workspace assets with transactional local BLOB storage.

Object storage can implement BlobStore without changing ownership or metadata.
No client paths, URLs, filenames or MIME sniffing from browser-supplied names.
"""

from __future__ import annotations

import io
import json
import wave
from typing import Protocol

from fastapi import HTTPException

from ..db import digest, dumps, ident, now

MAX_ASSET = 16 * 1024 * 1024
MAX_WORKSPACE_BYTES = 256 * 1024 * 1024
MAX_OWNER_BYTES = 512 * 1024 * 1024
AUDIO_KINDS = {"original_audio", "generated_audio", "processed_audio"}
JSON_KINDS = {"transcript", "analysis_result", "export_package", "provider_input"}


class BlobStore(Protocol):
    def put(self, c, key: str, raw: bytes) -> None: ...
    def get(self, c, key: str) -> bytes: ...


class SQLiteBlobStore:
    def put(self, c, key, raw):
        c.execute("INSERT INTO shared_blobs VALUES(?,?)", (key, raw))

    def get(self, c, key):
        row = c.execute("SELECT bytes FROM shared_blobs WHERE id=?", (key,)).fetchone()
        if not row:
            raise HTTPException(409, "Stored asset is missing.")
        return bytes(row[0])


def workspace(c, owner, wid):
    row = c.execute(
        "SELECT * FROM shared_workspaces WHERE id=? AND owner=?", (wid, owner)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Workspace not found.")
    return dict(row)


def asset(c, owner, aid, wid=None):
    row = c.execute(
        "SELECT * FROM shared_assets WHERE id=? AND owner=? AND (? IS NULL OR workspace=?)",
        (aid, owner, wid, wid),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Asset not found.")
    return dict(row)


def public_asset(row):
    return {
        k: row[k]
        for k in (
            "id",
            "workspace",
            "owner",
            "lineage",
            "version",
            "previous",
            "kind",
            "mime",
            "origin",
            "source_ref",
            "size",
            "checksum",
            "created",
        )
    }


def validate_bytes(kind, mime, raw):
    if not 0 < len(raw) <= MAX_ASSET:
        raise HTTPException(413, "Asset size is outside the local limit.")
    if kind in AUDIO_KINDS and mime == "audio/wav":
        try:
            with wave.open(io.BytesIO(raw), "rb") as f:
                n = f.getnframes()
                if (
                    f.getnchannels() not in (1, 2)
                    or f.getsampwidth() not in (1, 2, 3, 4)
                    or not 8000 <= f.getframerate() <= 48000
                    or not 0 < n / f.getframerate() <= 600
                    or n * f.getnchannels() * f.getsampwidth() > len(raw)
                    or len(f.readframes(n)) != n * f.getnchannels() * f.getsampwidth()
                ):
                    raise ValueError()
        except (wave.Error, EOFError, ValueError):
            raise HTTPException(422, "Invalid or unsupported PCM WAV.") from None
    elif kind == "uploaded_document" and mime == "application/pdf":
        # Opaque attachment only: no local PDF rendering/execution. Reject non-PDF,
        # truncated/encrypted/active-content markers conservatively (not an antivirus).
        if (
            len(raw) > 8 * 1024 * 1024
            or not raw.startswith(b"%PDF-")
            or b"%%EOF" not in raw[-2048:]
        ):
            raise HTTPException(422, "Invalid or oversized PDF.")
        if any(
            x in raw
            for x in (
                b"/JavaScript",
                b"/JS",
                b"/Launch",
                b"/EmbeddedFile",
                b"/OpenAction",
                b"/Encrypt",
            )
        ):
            raise HTTPException(422, "Active or encrypted PDF is not accepted.")
    elif kind in JSON_KINDS and mime == "application/json":
        try:
            payload = json.loads(raw)
            if not isinstance(payload, (dict, list)):
                raise TypeError()
            dumps(payload)  # rejects nonfinite JSON
        except (ValueError, TypeError, UnicodeError, RecursionError):
            raise HTTPException(422, "Invalid JSON asset.") from None
    else:
        raise HTTPException(415, "Unsupported asset kind or media type.")


def put(
    c,
    owner,
    wid,
    kind,
    mime,
    raw,
    *,
    previous=None,
    backend=None,
    origin="user_upload",
    source_ref=None,
):
    backend = backend or SQLiteBlobStore()
    workspace(c, owner, wid)
    validate_bytes(kind, mime, raw)
    if (
        c.execute(
            "SELECT count(*) FROM shared_assets WHERE owner=?", (owner,)
        ).fetchone()[0]
        >= 1500
    ):
        raise HTTPException(409, "Asset count limit reached.")
    if (
        c.execute(
            "SELECT coalesce(sum(size),0) FROM shared_assets WHERE workspace=?", (wid,)
        ).fetchone()[0]
        + len(raw)
        > MAX_WORKSPACE_BYTES
    ):
        raise HTTPException(409, "Workspace storage budget exhausted.")
    if (
        c.execute(
            "SELECT coalesce(sum(size),0) FROM shared_assets WHERE owner=?", (owner,)
        ).fetchone()[0]
        + len(raw)
        > MAX_OWNER_BYTES
    ):
        raise HTTPException(409, "Account storage budget exhausted.")
    aid, blob = ident(), ident()
    lineage, version = aid, 1
    if previous:
        prior = asset(c, owner, previous, wid)
        if prior["kind"] != kind or prior["mime"] != mime:
            raise HTTPException(409, "Asset version kind or MIME cannot change.")
        if (
            c.execute(
                "SELECT max(version) FROM shared_assets WHERE workspace=? AND lineage=?",
                (wid, prior["lineage"]),
            ).fetchone()[0]
            != prior["version"]
        ):
            raise HTTPException(409, "Asset version changed; refresh first.")
        lineage, version = prior["lineage"], prior["version"] + 1
    backend.put(c, blob, raw)
    c.execute(
        """INSERT INTO shared_assets(id,workspace,owner,lineage,version,previous,kind,mime,origin,source_ref,size,checksum,blob,created)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            aid,
            wid,
            owner,
            lineage,
            version,
            previous,
            kind,
            mime,
            origin,
            source_ref,
            len(raw),
            digest(raw),
            blob,
            now(),
        ),
    )
    return public_asset(asset(c, owner, aid, wid))


def read(c, owner, aid, wid=None, *, backend=None):
    row = asset(c, owner, aid, wid)
    raw = (backend or SQLiteBlobStore()).get(c, row["blob"])
    if len(raw) != row["size"] or digest(raw) != row["checksum"]:
        raise HTTPException(409, "Asset checksum or byte length mismatch.")
    return row, raw
