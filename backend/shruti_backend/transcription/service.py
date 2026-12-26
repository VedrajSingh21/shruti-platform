"""Source-scoped transcription requests. Audio chunks are real analysis samples."""

import io
import json
import wave

from fastapi import HTTPException

from ..audio_library.store import owned as owned_audio
from ..audio_library.store import verify_version
from ..config import foundation_ready
from ..db import digest, dumps, ident, now
from ..foundation.assets import MAX_ASSET, put, read
from ..foundation.contracts import ASR, validate_operation
from ..foundation.contracts import Submit as SharedSubmit
from ..foundation.jobs import enqueue
from ..foundation.jobs import owned as owned_job
from ..foundation.jobs import view as job_view
from .contracts import MAX_PARTS, RATE, Plan


def frames_for(c, row):
    verify_version(c, row)
    try:
        with (
            c.blobopen(
                "library_media", "bytes", row["analysis"], readonly=True
            ) as blob,
            wave.open(blob, "rb") as w,
        ):
            if (
                w.getframerate(),
                w.getnchannels(),
                w.getsampwidth(),
                w.getcomptype(),
            ) != (RATE, 1, 2, "NONE"):
                raise ValueError()
            n = w.getnframes()
            if n <= 0 or n * 2 + 44 > row["analysis_size"]:
                raise ValueError()
            return n
    except (ValueError, EOFError, wave.Error):
        raise HTTPException(409, "Invalid stored analysis audio.") from None


def frame_ms(n):
    return round(n * 1000 / RATE)


def spec_for(body, asset):
    return ASR(
        operation="speech_recognition",
        asset_id=asset,
        **body.model_dump(
            exclude={
                "asset_id",
                "idempotency_key",
                "permits_provider_processing",
                "confirms_free_credits_and_no_billing",
            }
        ),
    )


def plan(c, settings, user, body):
    row = owned_audio(c, user["id"], body.asset_id)
    try:
        validate_operation(settings, spec_for(body, row["id"]))
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    n = frames_for(c, row)
    if body.batch:
        if n * 2 + 44 > MAX_ASSET or n > 600 * RATE:
            raise HTTPException(
                422,
                "Batch analysis copy exceeds the current 16 MiB WAV limit; use chunked transcription or trim the recording.",
            )
        bounds = [(0, n)]
    else:
        # Exact non-overlapping sample boundaries, no arbitrary time rounding
        # in audio itself; no lost or duplicated samples. 30-second REST cap.
        bounds = [(i, min(i + 30 * RATE, n)) for i in range(0, n, 30 * RATE)]
        if len(bounds) > MAX_PARTS:
            raise HTTPException(
                422, "Select a recording up to 20 minutes or split it in Audio Library."
            )
    cfg = Plan.model_validate(
        body.model_dump(
            exclude={
                "idempotency_key",
                "permits_provider_processing",
                "confirms_free_credits_and_no_billing",
            }
        )
    ).model_dump(mode="json")
    sha = digest(
        dumps(
            {
                "configuration": cfg,
                "source": row["checksum"],
                "analysis": row["analysis_checksum"],
                "frames": n,
            }
        )
    )
    return row, bounds, cfg, sha


def chunk(c, row, start, end):
    with (
        c.blobopen("library_media", "bytes", row["analysis"], readonly=True) as blob,
        wave.open(blob, "rb") as w,
    ):
        w.setpos(start)
        pcm = w.readframes(end - start)
    if len(pcm) != (end - start) * 2:
        raise HTTPException(409, "Stored PCM recording is truncated.")
    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        w.writeframes(pcm)
    raw = f.getvalue()
    old = c.execute(
        "SELECT shared_asset FROM transcription_chunks WHERE source_asset=? AND analysis_sha=? AND start_frame=? AND end_frame=?",
        (row["id"], row["analysis_checksum"], start, end),
    ).fetchone()
    if old:
        _, stored = read(c, row["owner"], old[0], row["workspace"])
        if stored != raw:
            raise HTTPException(
                409, "Stored transcription chunk checksum does not match source audio."
            )
        return old[0]
    aid = put(
        c,
        row["owner"],
        row["workspace"],
        "processed_audio",
        "audio/wav",
        raw,
        origin="legacy_audio_import",
        source_ref=row["id"] + ":" + str(start) + ":" + str(end),
    )["id"]
    c.execute(
        "INSERT INTO transcription_chunks VALUES(?,?,?,?,?,?,?)",
        (
            row["id"],
            row["analysis_checksum"],
            start,
            end,
            row["owner"],
            row["workspace"],
            aid,
        ),
    )
    return aid


def request_row(c, uid, rid):
    row = c.execute(
        "SELECT * FROM transcription_requests WHERE owner=? AND id=?", (uid, rid)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Transcription job not found.")
    return dict(row)


def parts(c, row):
    return [
        dict(p)
        for p in c.execute(
            "SELECT * FROM transcription_parts WHERE request=? AND owner=? AND workspace=? ORDER BY ordinal",
            (row["id"], row["owner"], row["workspace"]),
        )
    ]


def request_view(c, row, include_text=False):
    p = []
    for part in parts(c, row):
        job = owned_job(c, row["owner"], part["job"])
        if (
            job["workspace"] != row["workspace"]
            or job["operation"] != "speech_recognition"
        ):
            raise HTTPException(409, "Transcription job provenance mismatch.")
        item = {
            "ordinal": part["ordinal"],
            "start_ms": frame_ms(part["start_frame"]),
            "end_ms": frame_ms(part["end_frame"]),
            "job": job_view(job),
        }
        if include_text and job["status"] == "completed":
            _, raw = read(c, row["owner"], job["output_ref"], row["workspace"])
            item["text"] = json.loads(raw)["transcript"]
        p.append(item)
    statuses = [x["job"]["status"] for x in p]
    complete = statuses.count("completed")
    linked = c.execute(
        "SELECT id FROM transcripts WHERE request=?", (row["id"],)
    ).fetchone()
    active = any(s in ("queued", "running", "cancellation_requested") for s in statuses)
    if linked:
        state = "completed"
    elif active or (complete == len(p) and not row["materialization_error"]):
        state = "processing"
    elif complete:
        state = "partial_failure"
    else:
        state = "failed"
    return {
        "id": row["id"],
        "asset_id": row["source_asset"],
        "workspace_id": row["workspace"],
        "duration_ms": row["duration_ms"],
        "configuration": json.loads(row["configuration"]),
        "created": row["created"],
        "status": state,
        "parts": p,
        "completed_parts": complete,
        "transcript_id": linked[0] if linked else None,
        "materialization_error": row["materialization_error"],
    }


def bind(c, row, key, sha):
    if (
        c.execute(
            "SELECT count(*) FROM transcription_keys WHERE owner=?", (row["owner"],)
        ).fetchone()[0]
        >= 2000
    ):
        raise HTTPException(409, "Transcription idempotency key limit reached.")
    c.execute(
        "INSERT INTO transcription_keys VALUES(?,?,?,?,?)",
        (row["owner"], row["workspace"], key, row["id"], sha),
    )


def submit(c, settings, user, body):
    row, bounds, cfg, sha = plan(c, settings, user, body)
    uid, wid = user["id"], row["workspace"]
    old = c.execute(
        "SELECT request,fingerprint FROM transcription_keys WHERE owner=? AND workspace=? AND key=?",
        (uid, wid, body.idempotency_key),
    ).fetchone()
    if old:
        if old["fingerprint"] != sha:
            raise HTTPException(409, "This transcription key has different inputs.")
        return request_view(c, request_row(c, uid, old["request"]))
    # Deduplicate the entire active operation, including already-successful
    # earlier chunks; never resubmit an unresolved dispatch under a new key.
    duplicate = c.execute(
        """SELECT r.* FROM transcription_requests r WHERE r.owner=? AND r.workspace=? AND r.fingerprint=? AND
         (EXISTS(SELECT 1 FROM transcription_parts p JOIN shared_jobs j ON j.id=p.job WHERE p.request=r.id AND
            (j.status IN ('queued','running','cancellation_requested') OR j.outcome_unknown=1 OR j.error_code IN ('provider_output_storage_failed','sensitive_response_rejected','cancelled_after_provider_finished')))
         OR (NOT EXISTS(SELECT 1 FROM transcripts t WHERE t.request=r.id) AND NOT EXISTS(SELECT 1 FROM transcription_parts p JOIN shared_jobs j ON j.id=p.job WHERE p.request=r.id AND j.status!='completed')))
         ORDER BY r.created,r.id LIMIT 1""",
        (uid, wid, sha),
    ).fetchone()
    if duplicate:
        bind(c, duplicate, body.idempotency_key, sha)
        return request_view(c, dict(duplicate))
    if not foundation_ready(settings, user):
        raise HTTPException(
            503, "Live provider access or confirmed free credits unavailable."
        )
    if (
        c.execute(
            "SELECT count(*) FROM transcription_requests WHERE owner=?", (uid,)
        ).fetchone()[0]
        >= 500
    ):
        raise HTTPException(409, "Transcription history limit reached.")
    rid = ident()
    c.execute(
        "INSERT INTO transcription_requests(id,owner,workspace,source_asset,source_sha,analysis_sha,duration_ms,configuration,fingerprint,created) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            rid,
            uid,
            wid,
            row["id"],
            row["checksum"],
            row["analysis_checksum"],
            frame_ms(bounds[-1][1]),
            dumps(cfg),
            sha,
            now(),
        ),
    )
    bind(c, request_row(c, uid, rid), body.idempotency_key, sha)
    for i, (start, end) in enumerate(bounds):
        aid = chunk(c, row, start, end)
        op = spec_for(body, aid)
        job = enqueue(
            c,
            settings,
            user,
            SharedSubmit(
                workspace_id=wid,
                idempotency_key="transcription:" + rid + ":" + str(i),
                input=op,
                permits_provider_processing=True,
                confirms_free_credits_and_no_billing=True,
            ),
            active_limit=MAX_PARTS,
        )
        c.execute(
            "INSERT INTO transcription_parts VALUES(?,?,?,?,?,?,?,?)",
            (rid, i, uid, wid, start, end, job["id"], aid),
        )
    return request_view(c, request_row(c, uid, rid))


def retry_failed(c, settings, user, rid, body):
    parent = request_row(c, user["id"], rid)
    uid, wid = parent["owner"], parent["workspace"]
    old = c.execute(
        "SELECT request FROM transcription_keys WHERE owner=? AND workspace=? AND key=?",
        (uid, wid, body.idempotency_key),
    ).fetchone()
    if old:
        replay = request_row(c, uid, old["request"])
        if replay["parent"] != rid:
            raise HTTPException(409, "Retry key belongs to another request.")
        return request_view(c, replay)
    original = parts(c, parent)
    jobs = [job_view(owned_job(c, uid, p["job"])) for p in original]
    if any(j["replay_blocked"] for j in jobs):
        raise HTTPException(
            409,
            "An active or uncertain provider result must be reconciled first; no blind retry.",
        )
    if not any(j["status"] in ("failed", "cancelled") for j in jobs):
        raise HTTPException(422, "No safely retryable failed provider parts.")
    if not foundation_ready(settings, user):
        raise HTTPException(
            503, "Live provider access or confirmed free credits unavailable."
        )
    cfg = Plan.model_validate(json.loads(parent["configuration"]))
    source, bounds, _, sha = plan(c, settings, user, cfg)
    if (
        sha != parent["fingerprint"]
        or source["checksum"] != parent["source_sha"]
        or [(p["start_frame"], p["end_frame"]) for p in original] != bounds
    ):
        raise HTTPException(409, "Source recording or request plan changed.")
    if (
        c.execute(
            "SELECT count(*) FROM transcription_requests WHERE owner=?", (uid,)
        ).fetchone()[0]
        >= 500
    ):
        raise HTTPException(409, "Transcription history limit reached.")
    # If a retry is already active (or awaiting materialization), return it
    # rather than buying new copies of the failed parts from another tab.
    duplicate = c.execute(
        """SELECT r.* FROM transcription_requests r WHERE r.parent=? AND r.owner=? AND
        (EXISTS(SELECT 1 FROM transcription_parts p JOIN shared_jobs j ON j.id=p.job WHERE p.request=r.id AND
          (j.status IN ('queued','running','cancellation_requested') OR j.outcome_unknown=1 OR j.error_code IN ('provider_output_storage_failed','sensitive_response_rejected','cancelled_after_provider_finished')))
          OR NOT EXISTS(SELECT 1 FROM transcription_parts p JOIN shared_jobs j ON j.id=p.job WHERE p.request=r.id AND j.status!='completed'))
        ORDER BY r.created,r.id LIMIT 1""",
        (rid, uid),
    ).fetchone()
    if duplicate:
        bind(c, duplicate, body.idempotency_key, sha)
        return request_view(c, dict(duplicate))
    new = ident()
    c.execute(
        "INSERT INTO transcription_requests(id,owner,workspace,source_asset,source_sha,analysis_sha,duration_ms,configuration,fingerprint,created,parent) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            new,
            uid,
            wid,
            parent["source_asset"],
            parent["source_sha"],
            parent["analysis_sha"],
            parent["duration_ms"],
            parent["configuration"],
            sha,
            now(),
            rid,
        ),
    )
    bind(c, request_row(c, uid, new), body.idempotency_key, sha)
    for p, j in zip(original, jobs):
        aid = chunk(c, source, p["start_frame"], p["end_frame"])
        if aid != p["input_asset"]:
            raise HTTPException(409, "Stored transcription analysis reference changed.")
        jid = j["id"]
        if j["status"] != "completed":
            jid = enqueue(
                c,
                settings,
                user,
                SharedSubmit(
                    workspace_id=wid,
                    idempotency_key="transcription:" + new + ":" + str(p["ordinal"]),
                    input=spec_for(cfg, aid),
                    permits_provider_processing=True,
                    confirms_free_credits_and_no_billing=True,
                ),
                active_limit=MAX_PARTS,
            )["id"]
        c.execute(
            "INSERT INTO transcription_parts VALUES(?,?,?,?,?,?,?,?)",
            (new, p["ordinal"], uid, wid, p["start_frame"], p["end_frame"], jid, aid),
        )
    return request_view(c, request_row(c, uid, new))
