"""Versioned library metadata and incremental SQLite BLOB I/O."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import tempfile
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import Response, StreamingResponse
from starlette.background import BackgroundTask

from ..db import dumps, ident, now
from ..foundation.assets import workspace
from .media import CHUNK, decode, file_hash, spool, trim

MAX_FILES = 10


def safe_name(name):
    # Only display metadata; never used as a storage path.
    value = re.split(r"[/\\]", name or "recording")[-1]
    value = "".join(c for c in value if c.isprintable() and c not in '\r\n"').strip()[
        :180
    ]
    return value or "recording"


def owned(c, uid, aid, wid=None):
    row = c.execute(
        "SELECT * FROM library_audio WHERE id=? AND owner=? AND (? IS NULL OR workspace=?)",
        (aid, uid, wid, wid),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Audio asset not found.")
    return dict(row)


def get_collection(c, uid, wid, cid):
    if cid is None:
        return
    if not c.execute(
        "SELECT 1 FROM library_collections WHERE id=? AND owner=? AND workspace=?",
        (cid, uid, wid),
    ).fetchone():
        raise HTTPException(404, "Collection not found in the selected workspace.")


def view(c, row, detail=False):
    allowed = (
        "id",
        "workspace",
        "filename",
        "display_name",
        "description",
        "source_type",
        "declared_source",
        "mime",
        "codec",
        "duration_ms",
        "sample_rate",
        "channels",
        "bitrate",
        "size",
        "checksum",
        "analysis_checksum",
        "analysis_size",
        "rights_confirmed",
        "consent",
        "collection",
        "lineage",
        "parent",
        "version",
        "source_ref",
        "created",
        "updated",
    )
    result = {k: row[k] for k in allowed}
    result["workspace_id"] = result.pop("workspace")
    result["tags"] = json.loads(row["tags"])
    result["original_storage_ref"] = "sqlite:media/" + str(row["original"])
    result["analysis_storage_ref"] = "sqlite:media/" + str(row["analysis"])
    result["analysis_format"] = {
        "mime": "audio/wav",
        "sample_rate": 16000,
        "channels": 1,
        "codec": "pcm_s16le",
    }
    if detail:
        result["links"] = [
            dict(r)
            for r in c.execute(
                "SELECT kind,target,created FROM library_links WHERE asset=? ORDER BY created",
                (row["id"],),
            )
        ]
        result["versions"] = [
            dict(r)
            for r in c.execute(
                "SELECT id,version,parent,checksum,display_name,created FROM library_audio WHERE workspace=? AND lineage=? ORDER BY version",
                (row["workspace"], row["lineage"]),
            )
        ]
        r = c.execute(
            "SELECT sample FROM library_legacy_bridge WHERE asset=?", (row["id"],)
        ).fetchone()
        result["analysis_sample_id"] = r[0] if r else None
    return result


def add_blob(c, path, size, checksum):
    rowid = c.execute(
        "INSERT INTO library_media(size,checksum,bytes) VALUES(?,?,zeroblob(?))",
        (size, checksum, size),
    ).lastrowid
    h = hashlib.sha256()
    n = 0
    with c.blobopen("library_media", "bytes", rowid) as blob, open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            blob.write(chunk)
            h.update(chunk)
            n += len(chunk)
    if n != size or h.hexdigest() != checksum:
        raise HTTPException(409, "Media bytes changed before storage.")
    return rowid


def verify_blob(c, ident):
    row = c.execute(
        "SELECT size,checksum FROM library_media WHERE id=?", (ident,)
    ).fetchone()
    if not row:
        raise HTTPException(409, "Stored audio bytes unavailable.")
    with c.blobopen("library_media", "bytes", ident, readonly=True) as b:
        h = hashlib.sha256()
        n = 0
        while chunk := b.read(CHUNK):
            n += len(chunk)
            h.update(chunk)
        if n != row["size"] or h.hexdigest() != row["checksum"]:
            raise HTTPException(409, "Stored audio checksum mismatch.")
    return dict(row)


def verify_version(c, row, *, original=True, analysis=True):
    """Check immutable version metadata against the actual retained blobs."""
    for enabled, ref, checksum, size in (
        (original, "original", "checksum", "size"),
        (analysis, "analysis", "analysis_checksum", "analysis_size"),
    ):
        if enabled:
            meta = verify_blob(c, row[ref])
            if meta["checksum"] != row[checksum] or meta["size"] != row[size]:
                raise HTTPException(
                    409, "Audio version metadata does not match stored bytes."
                )


def materialize(c, blob_id, path):
    verify_blob(c, blob_id)
    with (
        c.blobopen("library_media", "bytes", blob_id, readonly=True) as b,
        open(path, "wb") as f,
    ):
        while chunk := b.read(CHUNK):
            f.write(chunk)


def ingest(
    db,
    settings,
    uid,
    wid,
    source,
    filename,
    *,
    source_type="upload",
    declared_source="uploaded",
    consent="User confirms permission to store and use privately.",
    parent=None,
    source_ref=None,
    legacy_sample=None,
):
    with db.connect() as c:
        workspace(c, uid, wid)
        if parent:
            owned(c, uid, parent, wid)
    with tempfile.TemporaryDirectory(prefix="shruti-media-") as directory:
        original = Path(directory) / "original"
        analysis = Path(directory) / "analysis.wav"
        size, checksum = spool(
            source, original, settings.audio_upload_mib * 1024 * 1024
        )
        # Reuse exact content from the same workspace and provenance; metadata
        # edits remain explicit. Version creation never collapses history.
        with db.connect() as c:
            if not parent:
                prior = c.execute(
                    """SELECT * FROM library_audio WHERE workspace=? AND owner=? AND checksum=?
                         AND source_type=? AND declared_source=? AND coalesce(source_ref,'')=coalesce(?,'') AND parent IS NULL
                         ORDER BY created,id LIMIT 1""",
                    (wid, uid, checksum, source_type, declared_source, source_ref),
                ).fetchone()
                if prior:
                    verify_version(c, prior)
                    return view(c, dict(prior), True)
        info = decode(settings, original, analysis)
        analysis_size, analysis_sha = file_hash(analysis)
        with db.connect(write=True) as c:
            workspace(c, uid, wid)
            if not parent:
                prior = c.execute(
                    """SELECT * FROM library_audio WHERE workspace=? AND owner=? AND checksum=?
                     AND source_type=? AND declared_source=? AND coalesce(source_ref,'')=coalesce(?,'') AND parent IS NULL
                     ORDER BY created,id LIMIT 1""",
                    (wid, uid, checksum, source_type, declared_source, source_ref),
                ).fetchone()
                if prior:
                    verify_version(c, prior)
                    return view(c, dict(prior), True)
            aid = ident()
            lineage, version = aid, 1
            if parent:
                old = owned(c, uid, parent, wid)
                if (
                    c.execute(
                        "SELECT max(version) FROM library_audio WHERE lineage=? AND workspace=?",
                        (old["lineage"], wid),
                    ).fetchone()[0]
                    != old["version"]
                ):
                    raise HTTPException(
                        409, "Create a new version from the latest recording."
                    )
                lineage, version = old["lineage"], old["version"] + 1
            if (
                c.execute(
                    "SELECT count(*) FROM library_audio WHERE owner=?", (uid,)
                ).fetchone()[0]
                >= 1000
            ):
                raise HTTPException(409, "Audio library asset limit reached.")
            used = c.execute(
                "SELECT coalesce(sum(size+analysis_size),0) FROM library_audio WHERE owner=?",
                (uid,),
            ).fetchone()[0]
            if used + size + analysis_size > settings.audio_storage_mib * 1024 * 1024:
                raise HTTPException(409, "Audio library storage quota exhausted.")
            original_id = add_blob(c, original, size, checksum)
            analysis_id = add_blob(c, analysis, analysis_size, analysis_sha)
            filename = safe_name(filename)
            title = Path(filename).stem[:120] or "Recording"
            ts = now()
            c.execute(
                """INSERT INTO library_audio(id,workspace,owner,original,analysis,filename,display_name,description,
                source_type,declared_source,mime,codec,duration_ms,sample_rate,channels,bitrate,size,checksum,
                analysis_checksum,analysis_size,rights_confirmed,consent,tags,collection,lineage,parent,version,source_ref,waveform,created,updated)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?,?,?,?,?,?,?)""",
                (
                    aid,
                    wid,
                    uid,
                    original_id,
                    analysis_id,
                    filename,
                    title,
                    "",
                    source_type,
                    declared_source,
                    info["mime"],
                    info["codec"],
                    info["duration_ms"],
                    info["sample_rate"],
                    info["channels"],
                    info["bitrate"],
                    size,
                    checksum,
                    analysis_sha,
                    analysis_size,
                    consent,
                    "[]",
                    None,
                    lineage,
                    parent,
                    version,
                    source_ref,
                    dumps(info["waveform"]),
                    ts,
                    ts,
                ),
            )
            if legacy_sample:
                c.execute(
                    "INSERT INTO library_legacy_bridge VALUES(?,?,?,?,0)",
                    (aid, uid, legacy_sample, ts),
                )
            return view(c, owned(c, uid, aid), True)


def list_assets(c, uid, wid, query, kind, tag, collection, limit, offset):
    if wid:
        workspace(c, uid, wid)
    if collection:
        row = c.execute(
            "SELECT 1 FROM library_collections WHERE id=? AND owner=? AND (? IS NULL OR workspace=?)",
            (collection, uid, wid, wid),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Collection not found.")
    cond = ["owner=?"]
    args = [uid]
    for column, value in (
        ("workspace", wid),
        ("source_type", kind),
        ("collection", collection),
    ):
        if value:
            cond.append(column + "=?")
            args.append(value)
    if query:
        cond.append(
            "(instr(lower(display_name),lower(?))>0 OR instr(lower(filename),lower(?))>0 OR instr(lower(description),lower(?))>0 OR instr(lower(tags),lower(?))>0)"
        )
        args.extend([query] * 4)
    if tag:
        cond.append(
            "EXISTS (SELECT 1 FROM json_each(tags) WHERE lower(value)=lower(?))"
        )
        args.append(tag)
    where = " AND ".join(cond)
    total = c.execute(
        "SELECT count(*) FROM library_audio WHERE " + where, args
    ).fetchone()[0]
    rows = c.execute(
        "SELECT * FROM library_audio WHERE "
        + where
        + " ORDER BY updated DESC,id LIMIT ? OFFSET ?",
        (*args, limit, offset),
    )
    return {
        "items": [view(c, dict(r)) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def parse_range(value, size):
    if not value:
        return 0, size - 1, 200
    match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", value)
    if not match or not any(match.groups()):
        raise HTTPException(
            416, "Unsupported byte range.", headers={"Content-Range": f"bytes */{size}"}
        )
    a, b = match.groups()
    if not a:
        length = int(b)
        start = max(0, size - length)
        end = size - 1
    else:
        start = int(a)
        end = min(size - 1, int(b)) if b else size - 1
    if start < 0 or start >= size or end < start:
        raise HTTPException(
            416,
            "Byte range outside file.",
            headers={"Content-Range": f"bytes */{size}"},
        )
    return start, end, 206


def streaming(
    db,
    uid,
    aid,
    range_value,
    *,
    original=False,
    head=False,
    attachment=False,
    if_range=None,
):
    # A read transaction pins the bytes and metadata for this response; do not read a whole file into RAM.
    if getattr(db, "backend", "") == "postgresql":
        c = db.open_connection()
    else:
        c = sqlite3.connect(db.path, timeout=10, check_same_thread=False)
        c.row_factory = sqlite3.Row
    blob = None
    try:
        c.execute("BEGIN")
        row = owned(c, uid, aid)
        bid = row["original"] if original else row["analysis"]
        meta = verify_blob(c, bid)
        expected = row["checksum"] if original else row["analysis_checksum"]
        expected_size = row["size"] if original else row["analysis_size"]
        if meta["checksum"] != expected or meta["size"] != expected_size:
            raise HTTPException(409, "Audio metadata checksum or size mismatch.")
        # Respect a strong If-Range validator, otherwise return the full file.
        if if_range and if_range != '"' + expected + '"':
            range_value = None
        start, end, status = parse_range(range_value, meta["size"])
        mime = row["mime"] if original else "audio/wav"
        ext = {
            "audio/wav": "wav",
            "audio/mpeg": "mp3",
            "audio/flac": "flac",
            "audio/aac": "aac",
            "audio/mp4": "m4a",
            "audio/ogg": "ogg",
            "audio/webm": "webm",
            "video/webm": "webm",
            "video/mp4": "mp4",
            "video/quicktime": "mov",
        }.get(mime, "bin")
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Length": str(end - start + 1),
            "ETag": '"' + expected + '"',
            "X-Shruti-Audio-Sha256": expected,
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'{"attachment" if attachment else "inline"}; filename="shruti-{aid}.{ext}"',
        }
        if status == 206:
            headers["Content-Range"] = f"bytes {start}-{end}/{meta['size']}"
        if head:
            c.close()
            return Response(status_code=status, headers=headers, media_type=mime)
        blob = c.blobopen("library_media", "bytes", bid, readonly=True)
        blob.seek(start)

        closed = False

        def close_stream():
            nonlocal closed
            if not closed:
                closed = True
                blob.close()
                c.close()

        def chunks():
            try:
                remaining = end - start + 1
                while remaining:
                    data = blob.read(min(CHUNK, remaining))
                    if not data:
                        break
                    remaining -= len(data)
                    yield data
            finally:
                close_stream()

        return StreamingResponse(
            chunks(),
            media_type=mime,
            status_code=status,
            headers=headers,
            background=BackgroundTask(close_stream),
        )
    except BaseException:
        if blob:
            blob.close()
        c.close()
        raise


def create_trim(db, settings, uid, aid, start_ms, end_ms):
    with tempfile.TemporaryDirectory(prefix="shruti-trim-") as folder:
        src = Path(folder) / "original"
        dest = Path(folder) / "trim.wav"
        with db.connect() as c:
            row = owned(c, uid, aid)
            if (
                not 0 <= start_ms < end_ms <= row["duration_ms"]
                or end_ms - start_ms < 100
            ):
                raise HTTPException(422, "Select a valid interval of at least 100 ms.")
            verify_version(c, row)
            materialize(c, row["original"], src)
        trim(settings, src, dest, start_ms, end_ms)
        with open(dest, "rb") as f:
            return ingest(
                db,
                settings,
                uid,
                row["workspace"],
                f,
                Path(row["filename"]).stem + "-trim.wav",
                source_type="processed",
                declared_source=row["declared_source"],
                consent=row["consent"],
                parent=aid,
                source_ref=aid,
            )


def delete(c, uid, aid):
    row = owned(c, uid, aid)
    if (
        c.execute("SELECT 1 FROM library_links WHERE asset=?", (aid,)).fetchone()
        or c.execute("SELECT 1 FROM library_audio WHERE parent=?", (aid,)).fetchone()
        or c.execute(
            "SELECT 1 FROM library_shared_bridge WHERE asset=?", (aid,)
        ).fetchone()
        or c.execute(
            "SELECT 1 FROM transcription_requests WHERE source_asset=?", (aid,)
        ).fetchone()
        or c.execute(
            "SELECT 1 FROM news_ingestion_documents WHERE audio_asset=?", (aid,)
        ).fetchone()
        or c.execute("SELECT 1 FROM voice_analyses WHERE asset=?", (aid,)).fetchone()
        or c.execute(
            "SELECT 1 FROM comparison_lab_inputs WHERE asset=?", (aid,)
        ).fetchone()
        or c.execute(
            "SELECT 1 FROM audio_refinement_inputs WHERE asset=?", (aid,)
        ).fetchone()
        or c.execute(
            "SELECT 1 FROM audio_refinement_outputs WHERE asset=?", (aid,)
        ).fetchone()
        or c.execute(
            "SELECT 1 FROM speech_verification_runs WHERE asset=?", (aid,)
        ).fetchone()
        or c.execute("SELECT 1 FROM voice_profile_references WHERE asset_id=?", (aid,)).fetchone()
        or c.execute("SELECT 1 FROM atlas_dataset_files WHERE asset_id=?", (aid,)).fetchone()
        or c.execute("SELECT 1 FROM atlas_dataset_version_files WHERE asset_id=?", (aid,)).fetchone()
        or c.execute("SELECT 1 FROM beta_trials WHERE audio_asset=?", (aid,)).fetchone()
        or c.execute("SELECT 1 FROM beta_control_refs WHERE asset_id=?", (aid,)).fetchone()
        or row["source_type"] == "provider_generated"
    ):
        raise HTTPException(
            409,
            "Audio is retained by a story, experiment, version or provider evidence.",
        )
    mapped = c.execute(
        "SELECT sample,copied FROM library_legacy_bridge WHERE asset=?", (aid,)
    ).fetchone()
    if mapped:
        sample = mapped["sample"]
        # Preserve bytes used by the existing newsroom/research release and analysis ledger.
        if (
            c.execute("SELECT 1 FROM news_assets WHERE sample=?", (sample,)).fetchone()
            or c.execute(
                "SELECT 1 FROM research_runs WHERE sample_id=?", (sample,)
            ).fetchone()
            or c.execute(
                "SELECT 1 FROM project_resources WHERE kind='audio' AND resource=?",
                (sample,),
            ).fetchone()
            or c.execute("SELECT 1 FROM reviews WHERE audio_id=?", (sample,)).fetchone()
            or c.execute(
                "SELECT 1 FROM audio WHERE id=? AND dataset IS NOT NULL", (sample,)
            ).fetchone()
            or any(
                sample in r[0]
                for r in c.execute(
                    "SELECT report FROM profiles WHERE owner=? UNION ALL SELECT report FROM experiments WHERE owner=? UNION ALL SELECT input FROM experiments WHERE owner=?",
                    (uid, uid, uid),
                )
            )
        ):
            raise HTTPException(
                409, "Audio is retained by editorial or research evidence."
            )
        c.execute("DELETE FROM library_legacy_bridge WHERE asset=?", (aid,))
        if (
            mapped["copied"]
            and not c.execute(
                "SELECT 1 FROM library_legacy_bridge WHERE sample=?", (sample,)
            ).fetchone()
        ):
            c.execute("DELETE FROM audio WHERE id=? AND owner=?", (sample, uid))
    c.execute("DELETE FROM library_audio WHERE id=? AND owner=?", (aid, uid))
    c.execute(
        "DELETE FROM library_media WHERE id IN (?,?)",
        (row["original"], row["analysis"]),
    )
    return {"deleted": True}
