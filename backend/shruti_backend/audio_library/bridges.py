"""Reuse library data in existing tools without uploading again or bypassing reviews."""

from __future__ import annotations

import io
import json

from fastapi import HTTPException

from ..audio import measure
from ..db import digest, dumps, now
from ..foundation.assets import put as put_shared
from ..foundation.assets import read as read_shared
from ..newsroom.service import access
from .store import ingest, owned, verify_version, view


def analysis_copy(c, row, max_seconds):
    if row["duration_ms"] > max_seconds * 1000:
        raise HTTPException(
            422, f"Select or trim a recording to {max_seconds} seconds for this tool."
        )
    verify_version(c, row)
    if row["analysis_size"] > 16 * 1024 * 1024:
        raise HTTPException(409, "Analysis bytes exceed tool limits.")
    with c.blobopen("library_media", "bytes", row["analysis"], readonly=True) as blob:
        return blob.read()


def cached_sample(c, uid, row, dataset_id=None):
    """Validate the exact mapped legacy sample before any reuse."""
    existing = c.execute(
        """SELECT a.report,a.dataset,a.digest,a.wav,b.copied
        FROM library_legacy_bridge b JOIN audio a ON a.id=b.sample AND a.owner=b.owner
        WHERE b.asset=? AND b.owner=?""",
        (row["id"], uid),
    ).fetchone()
    if not existing:
        return None
    verify_version(c, row)
    expected = row["analysis_checksum"] if existing["copied"] else row["checksum"]
    report = json.loads(existing["report"])
    if (
        digest(bytes(existing["wav"])) != expected
        or existing["digest"] != expected
        or report.get("checksumSha256") != expected
        or not report.get("rightsAttested")
        or report.get("sourceType") != row["declared_source"]
    ):
        raise HTTPException(
            409, "Mapped research recording no longer matches its library version."
        )
    if dataset_id and existing["dataset"] != dataset_id:
        raise HTTPException(
            409,
            "Recording already analyzed; assign the existing sample to the dataset separately.",
        )
    return report


def inspect(db, uid, aid, language, transcript, dataset_id=None):
    with db.connect() as c:
        row = owned(c, uid, aid)
        if (
            dataset_id
            and not c.execute(
                "SELECT 1 FROM datasets WHERE owner=? AND id=?", (uid, dataset_id)
            ).fetchone()
        ):
            raise HTTPException(404, "Dataset not found.")
        existing = cached_sample(c, uid, row, dataset_id)
        if existing:
            return existing
        raw = analysis_copy(c, row, 60)
    try:
        report, measurement = measure(
            raw,
            row["display_name"],
            language,
            transcript,
            row["declared_source"],
            wait=True,
        )
    except ValueError:
        raise HTTPException(
            422,
            "Recording cannot be inspected; check the analysis duration and PCM format.",
        ) from None
    with db.connect(write=True) as c:
        current = owned(c, uid, aid)
        # Re-read after asynchronous measurement; do not create a bridge for
        # a removed or altered version, or return an unverified concurrent bridge.
        verify_version(c, current)
        if (
            current["analysis_checksum"] != row["analysis_checksum"]
            or digest(raw) != current["analysis_checksum"]
        ):
            raise HTTPException(409, "Audio version changed during inspection.")
        existing = cached_sample(c, uid, current, dataset_id)
        if existing:
            return existing
        count, total = c.execute(
            "SELECT count(*),coalesce(sum(length(wav)),0) FROM audio WHERE owner=?",
            (uid,),
        ).fetchone()
        if count >= 200 or total + len(raw) > 256 * 1024 * 1024:
            raise HTTPException(409, "Existing research audio storage limit reached.")
        if dataset_id:
            if not c.execute(
                "SELECT 1 FROM datasets WHERE owner=? AND id=?", (uid, dataset_id)
            ).fetchone():
                raise HTTPException(404, "Dataset not found.")
            if c.execute(
                "SELECT 1 FROM audio WHERE owner=? AND dataset=? AND digest=?",
                (uid, dataset_id, report["checksumSha256"]),
            ).fetchone():
                raise HTTPException(
                    409, "The dataset already contains this audio checksum."
                )
        c.execute(
            "INSERT INTO audio VALUES(?,?,?,?,?,?,?,?)",
            (
                report["id"],
                uid,
                dataset_id,
                report["checksumSha256"],
                raw,
                dumps(report),
                dumps(measurement),
                now(),
            ),
        )
        c.execute(
            "INSERT INTO library_legacy_bridge VALUES(?,?,?,?,1)",
            (aid, uid, report["id"], now()),
        )
        if dataset_id:
            c.execute(
                "UPDATE datasets SET version=version+1 WHERE owner=? AND id=?",
                (uid, dataset_id),
            )
        return report


def attach(c, uid, aid, kind, target, confirm_share=False):
    row = owned(c, uid, aid)
    verify_version(c, row)
    if kind == "story":
        # Metadata reference only; no narration approval or automatic sharing.
        access(c, uid, target, {"owner", "editor"})
        if not confirm_share:
            raise HTTPException(
                422, "Confirm the story attachment and authorized editorial context."
            )
    elif kind == "experiment":
        if not c.execute(
            "SELECT 1 FROM experiments WHERE id=? AND owner=?", (target, uid)
        ).fetchone():
            raise HTTPException(404, "Experiment not found.")
    else:
        raise HTTPException(422, "Unknown attachment target.")
    c.execute(
        "INSERT OR IGNORE INTO library_links VALUES(?,?,?,?,?)",
        (aid, kind, target, uid, now()),
    )
    return view(c, row, True)


def shared_copy(db, uid, aid):
    with db.connect(write=True) as c:
        row = owned(c, uid, aid)
        existing = c.execute(
            "SELECT shared_asset FROM library_shared_bridge WHERE asset=? AND owner=?",
            (aid, uid),
        ).fetchone()
        if existing:
            verify_version(c, row)
            saved, raw = read_shared(c, uid, existing[0], row["workspace"])
            if saved["checksum"] != row["analysis_checksum"]:
                raise HTTPException(409, "Shared audio copy checksum mismatch.")
            return {
                "asset_id": existing[0],
                "workspace_id": row["workspace"],
                "checksum": saved["checksum"],
            }
        raw = analysis_copy(c, row, 30)
        meta = put_shared(
            c,
            uid,
            row["workspace"],
            "processed_audio",
            "audio/wav",
            raw,
            source_ref=aid,
            origin="legacy_audio_import",
        )
        c.execute(
            "INSERT INTO library_shared_bridge VALUES(?,?,?,?)",
            (aid, uid, meta["id"], now()),
        )
        return {
            "asset_id": meta["id"],
            "workspace_id": row["workspace"],
            "checksum": meta["checksum"],
        }


def import_recording(db, settings, uid, wid, source, reference):
    with db.connect() as c:
        if source == "legacy":
            row = c.execute(
                "SELECT wav,digest,report FROM audio WHERE owner=? AND id=?",
                (uid, reference),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Recording not found.")
            report = json.loads(row["report"])
            raw = bytes(row["wav"])
            if (
                not report.get("rightsAttested")
                or digest(raw) != row["digest"]
                or report.get("checksumSha256") != row["digest"]
            ):
                raise HTTPException(
                    409, "Recording rights or byte integrity not verified."
                )
            declared = report.get("sourceType", "uploaded")
            if declared not in ("uploaded", "human_reference", "ai_generated"):
                declared = "uploaded"
            title = (report.get("title") or "Existing recording") + ".wav"
            kind = "legacy_import"
        else:
            row, raw = read_shared(c, uid, reference, wid)
            if (
                row["mime"] != "audio/wav"
                or row["kind"] != "generated_audio"
                or row["origin"] != "provider_output"
            ):
                raise HTTPException(
                    422,
                    "Only a validated generated audio result may be imported from a provider job.",
                )
            if not c.execute(
                "SELECT 1 FROM shared_jobs WHERE owner=? AND workspace=? AND output_ref=? AND status='completed' AND operation='speech_generation'",
                (uid, wid, reference),
            ).fetchone():
                raise HTTPException(409, "The generation job is not completed.")
            declared = "ai_generated"
            kind = "provider_generated"
            title = "Generated narration.wav"
    return ingest(
        db,
        settings,
        uid,
        wid,
        io.BytesIO(raw),
        title,
        source_type=kind,
        declared_source=declared,
        source_ref=reference,
        legacy_sample=reference if source == "legacy" else None,
    )
