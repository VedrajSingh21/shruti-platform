"""Owner-scoped durable measurement cache and analysis evidence."""

from __future__ import annotations

import io
import json
import tempfile
import threading
import wave
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException

from ..audio_library.store import materialize, owned, verify_version
from ..db import digest, dumps, ident, now
from ..transcription import versions
from .dsp import VERSION, features

SLOTS = threading.BoundedSemaphore(2)
MAX_ANALYSES = 120
MAX_PAYLOAD_BYTES = 5 * 1024 * 1024


def _row(c, uid, aid):
    row = c.execute(
        "SELECT * FROM voice_analyses WHERE id=? AND owner=?", (aid, uid)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Voice analysis not found.")
    return dict(row)


def _source(c, row):
    asset = owned(c, row["owner"], row["asset"], row["workspace"])
    verify_version(c, asset)
    if (
        asset["checksum"] != row["asset_checksum"]
        or asset["analysis_checksum"] != row["analysis_checksum"]
    ):
        raise HTTPException(
            409, "Measurement source changed or failed integrity validation."
        )
    return asset


def _payload(row):
    if row["status"] != "completed":
        raise HTTPException(409, "Analysis has not completed.")
    if not row["payload"] or digest(row["payload"]) != row["payload_checksum"]:
        raise HTTPException(409, "Stored measurement evidence integrity mismatch.")
    return json.loads(row["payload"])


def _annotations(c, row):
    return [
        dict(r)
        for r in c.execute(
            "SELECT id,actor,start_ms,end_ms,event_id,kind,note,created FROM voice_analysis_annotations WHERE analysis=? ORDER BY created,id",
            (row["id"],),
        )
    ]


def get_analysis(db, uid, id):
    with db.connect() as c:
        c.execute("BEGIN")
        row = _row(c, uid, id)
        _source(c, row)
        result = _payload(row)
        config = json.loads(row["configuration"])
        if digest(dumps(config)) != row["fingerprint"]:
            raise HTTPException(409, "Analysis configuration integrity mismatch.")
        if row["transcript_id"]:
            tr, req = versions.verified_source(c, uid, row["transcript_id"])
            revision = versions.revision(c, tr, config["transcript_version"])
            if (
                revision["id"] != row["transcript_revision"]
                or revision["checksum"] != config["transcript_checksum"]
                or req["source_asset"] != row["asset"]
            ):
                raise HTTPException(409, "Pinned transcript evidence changed.")
        return {
            "id": id,
            "asset_id": row["asset"],
            "asset_checksum": row["asset_checksum"],
            "analysis_checksum": row["analysis_checksum"],
            "algorithm_version": row["algorithm_version"],
            "payload_checksum": row["payload_checksum"],
            "configuration": config,
            "status": row["status"],
            "created": row["created"],
            "completed": row["completed"],
            "annotations": _annotations(c, row),
            **result,
        }


def analyze_asset(
    db, settings, uid, asset_id, transcript_id=None, transcript_version=None
):
    if transcript_version is not None and transcript_id is None:
        raise HTTPException(
            422, "A transcript version requires a transcript identifier."
        )
    with db.connect() as c:
        asset = owned(c, uid, asset_id)
        verify_version(c, asset)
        if transcript_id:
            tr, req = versions.verified_source(c, uid, transcript_id)
            if (
                req["source_asset"] != asset_id
                or req["source_sha"] != asset["checksum"]
            ):
                raise HTTPException(
                    409, "Transcript does not correspond to this exact recording."
                )
            transcript = versions.revision(c, tr, transcript_version)
            if transcript["kind"] not in {"provider_original", "human_corrected"}:
                raise HTTPException(
                    422,
                    "Use an original or human-corrected transcript for speaking rate, not a translation.",
                )
        else:
            transcript = None
        config = {
            "asset_id": asset_id,
            "asset_checksum": asset["checksum"],
            "analysis_checksum": asset["analysis_checksum"],
            "algorithm_version": VERSION,
            "transcript_id": transcript_id,
            "transcript_version": transcript["version"] if transcript else None,
            "transcript_checksum": transcript["checksum"] if transcript else None,
            "configuration": {
                "analysis_hz": 16000,
                "pitch_range_hz": [60, 500],
                "frame_ms": 50,
                "clip_threshold": 32767 / 32768,
            },
        }
        fingerprint = digest(dumps(config))
        existing = c.execute(
            "SELECT id,status FROM voice_analyses WHERE owner=? AND fingerprint=?",
            (uid, fingerprint),
        ).fetchone()
    if existing and existing["status"] == "completed":
        return get_analysis(db, uid, existing["id"])
    if not SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Local acoustic analysis is busy. Retry shortly.")
    analysis_id = None
    try:
        with db.connect(write=True) as c:
            existing = c.execute(
                "SELECT id,status,created FROM voice_analyses WHERE owner=? AND fingerprint=?",
                (uid, fingerprint),
            ).fetchone()
            if existing:
                analysis_id = existing["id"]
                if existing["status"] == "completed":
                    return get_analysis(db, uid, analysis_id)
                if existing["status"] == "running":
                    try:
                        elapsed = (
                            datetime.now(UTC)
                            - datetime.fromisoformat(existing["created"])
                        ).total_seconds()
                    except (ValueError, TypeError):
                        elapsed = 0
                    if elapsed < 600:
                        analysis_id = None
                        raise HTTPException(
                            409,
                            "Analysis is already running or was interrupted recently.",
                        )
                c.execute(
                    "UPDATE voice_analyses SET status='running',error=NULL,created=?,completed=NULL WHERE id=?",
                    (now(), analysis_id),
                )
            else:
                if (
                    c.execute(
                        "SELECT count(*) FROM voice_analyses WHERE owner=?", (uid,)
                    ).fetchone()[0]
                    >= MAX_ANALYSES
                ):
                    raise HTTPException(409, "Local analysis history limit reached.")
                analysis_id = ident()
                c.execute(
                    """INSERT INTO voice_analyses(id,owner,workspace,asset,asset_checksum,analysis_checksum,algorithm_version,transcript_id,transcript_revision,configuration,fingerprint,status,created)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        analysis_id,
                        uid,
                        asset["workspace"],
                        asset_id,
                        asset["checksum"],
                        asset["analysis_checksum"],
                        VERSION,
                        transcript_id,
                        transcript["id"] if transcript else None,
                        dumps(config),
                        fingerprint,
                        "running",
                        now(),
                    ),
                )
        with tempfile.TemporaryDirectory(prefix="shruti-anatomy-") as folder:
            original = Path(folder) / "original"
            canonical = Path(folder) / "analysis.wav"
            with db.connect() as c:
                row = _row(c, uid, analysis_id)
                source = _source(c, row)
                materialize(c, source["original"], original)
                materialize(c, source["analysis"], canonical)
            try:
                result = features(settings, original, canonical, asset, transcript)
            except HTTPException:
                raise
            except (
                ValueError,
                wave.Error,
                OSError,
                EOFError,
                MemoryError,
                FloatingPointError,
            ):
                raise HTTPException(
                    422, "Audio features could not be measured safely."
                ) from None
        payload = dumps(result)
        if len(payload.encode()) > MAX_PAYLOAD_BYTES:
            raise HTTPException(
                413, "Measured result exceeds the local evidence limit."
            )
        with db.connect(write=True) as c:
            _source(c, _row(c, uid, analysis_id))
            c.execute(
                "UPDATE voice_analyses SET status='completed',payload=?,payload_checksum=?,completed=? WHERE id=? AND status='running'",
                (payload, digest(payload), now(), analysis_id),
            )
        return get_analysis(db, uid, analysis_id)
    except Exception as exc:
        if analysis_id:
            with db.connect(write=True) as c:
                c.execute(
                    "UPDATE voice_analyses SET status='failed',error=?,completed=? WHERE id=? AND status='running'",
                    (
                        str(exc.detail)[:200]
                        if isinstance(exc, HTTPException)
                        else "Measured processing interrupted.",
                        now(),
                        analysis_id,
                    ),
                )
        raise
    finally:
        SLOTS.release()


def region_export(db, uid, id, start, end):
    with db.connect() as c:
        row = _row(c, uid, id)
        asset = _source(c, row)
        result = _payload(row)
        duration = result["summary"]["duration_ms"]
        if not 0 <= start < end <= duration + 0.5 or end - start > 120000:
            raise HTTPException(422, "Select a valid region up to 120 seconds.")
        with tempfile.TemporaryDirectory(prefix="shruti-region-") as temp:
            source = Path(temp) / "analysis.wav"
            materialize(c, asset["analysis"], source)
            with wave.open(str(source), "rb") as w:
                rate = w.getframerate()
                first = min(w.getnframes(), round(start * rate / 1000))
                last = min(w.getnframes(), round(end * rate / 1000))
                if first >= last:
                    raise HTTPException(
                        422, "Selected region is shorter than one sample."
                    )
                w.setpos(first)
                raw = w.readframes(last - first)
                output = io.BytesIO()
                with wave.open(output, "wb") as dest:
                    dest.setparams(w.getparams())
                    dest.writeframes(raw)
                return output.getvalue()


def annotate(db, uid, id, start, end, kind, note, event_id, listened_confirmed=False):
    analysis = get_analysis(db, uid, id)
    duration = analysis["summary"]["duration_ms"]
    if not 0 <= start < end <= duration + 0.5:
        raise HTTPException(
            422, "Annotation interval lies outside the selected recording."
        )
    if kind != "note":
        if not listened_confirmed:
            raise HTTPException(
                422,
                "Listen to this exact candidate and explicitly confirm human review.",
            )
        event = next(
            (
                e
                for e in analysis["events"]
                if e["id"] == event_id and e["kind"] == "candidate_breath"
            ),
            None,
        )
        if (
            not event
            or abs(event["start_ms"] - start) > 1
            or abs(event["end_ms"] - end) > 1
        ):
            raise HTTPException(
                422, "Human breath decision must identify the exact candidate interval."
            )
    with db.connect(write=True) as c:
        if (
            c.execute(
                "SELECT count(*) FROM voice_analysis_annotations WHERE analysis=?",
                (id,),
            ).fetchone()[0]
            >= 500
        ):
            raise HTTPException(409, "Annotation limit reached.")
        annotation_id = ident()
        c.execute(
            "INSERT INTO voice_analysis_annotations VALUES(?,?,?,?,?,?,?,?,?)",
            (annotation_id, id, uid, start, end, event_id, kind, note, now()),
        )
        return dict(
            c.execute(
                "SELECT * FROM voice_analysis_annotations WHERE id=?", (annotation_id,)
            ).fetchone()
        )


def save_experiment(db, uid, id, title):
    result = get_analysis(db, uid, id)
    payload = {
        "analysis_id": id,
        "asset_id": result["asset_id"],
        "asset_checksum": result["asset_checksum"],
        "algorithm_version": result["algorithm_version"],
        "payload_checksum": result["payload_checksum"],
        "summary": result["summary"],
        "annotations": result["annotations"],
        "scope": "Local DSP measurements; breath annotations are subjective.",
    }
    with db.connect(write=True) as c:
        if (
            c.execute(
                "SELECT count(*) FROM experiments WHERE owner=?", (uid,)
            ).fetchone()[0]
            >= 200
        ):
            raise HTTPException(409, "Experiment limit reached.")
        eid = ident()
        report = {
            "id": eid,
            "title": title,
            "pillar": "Voice Anatomy",
            "model": "Local DSP",
            "voice": "Not specified",
            "language": "und",
            "datasetVersion": "Private recordings",
            "benchmarkVersion": VERSION,
            "status": "Pilot",
            "verificationStatus": "Unverified",
            "timestamp": now(),
            "summary": "Measured acoustic evidence; no speech fidelity or AI classification assertion.",
            "checksum": "sha256:" + digest(dumps(payload)),
        }
        c.execute(
            "INSERT INTO experiments VALUES(?,?,?,?,?,?)",
            (eid, uid, "voice_anatomy", dumps(report), dumps(payload), now()),
        )
        c.execute(
            "INSERT INTO voice_analysis_experiments VALUES(?,?,?,?)",
            (id, eid, uid, now()),
        )
        return report


def waveform_window(db, uid, id, start, end):
    """Exact min/max samples for a bounded zoom window, no provider calls."""
    import math

    import numpy as np

    if start >= end:
        raise HTTPException(422, "Invalid waveform window.")
    with db.connect() as c:
        row = _row(c, uid, id)
        asset = _source(c, row)
        duration = _payload(row)["summary"]["duration_ms"]
        if not 0 <= start < end <= duration + 1:
            raise HTTPException(422, "Waveform window lies outside the recording.")
        with tempfile.TemporaryDirectory(prefix="shruti-waveform-") as tmp:
            source = Path(tmp) / "analysis.wav"
            materialize(c, asset["analysis"], source)
            with wave.open(str(source), "rb") as w:
                rate = w.getframerate()
                first = min(w.getnframes(), round(start * rate / 1000))
                last = min(w.getnframes(), round(end * rate / 1000))
                if first >= last:
                    raise HTTPException(422, "Window contains no complete samples.")
                step = max(1, math.ceil((last - first) / 1200))
                w.setpos(first)
                peaks = []
                while w.tell() < last:
                    i = w.tell()
                    data = np.frombuffer(w.readframes(min(step, last - i)), dtype="<i2")
                    if not len(data):
                        raise HTTPException(409, "Analysis samples incomplete.")
                    peaks.append(
                        [
                            round(i * 1000 / rate, 3),
                            round(float(data.min()) / 32768, 5),
                            round(float(data.max()) / 32768, 5),
                        ]
                    )
                return peaks
