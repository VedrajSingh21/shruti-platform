"""Convert bounded measured audio to the existing frontend contract."""

import json
import statistics
import threading

from fastapi import HTTPException

from .acoustic_model import inspect_signal
from .acoustics import _decode_pcm, _pcm_chunks, analyze_wav
from .db import digest, dumps, ident, now

SLOT = threading.BoundedSemaphore(1)
MAX_BYTES = 16 * 1024 * 1024


def avg(values):
    return round(statistics.mean(values), 3) if values else None


def measure(
    raw, title, language="und", transcript="", source="uploaded", *, wait=False
):
    acquired = SLOT.acquire(timeout=30) if wait else SLOT.acquire(False)
    if not acquired:
        raise ValueError("Another audio analysis is running; retry shortly.")
    try:
        data = analyze_wav(raw)
        signal = inspect_signal(raw)
        rate, ch, bits, pcm = _pcm_chunks(raw)
        native, clip = _decode_pcm(pcm, ch, bits)
        pitches = [x["hz"] for x in data["pitch"] if x["hz"] is not None]
        rms = data["metrics"]["rms_dbfs"]
        regions = []
        for kind, events in (
            ("pause", data["pauses"]),
            ("candidate_breath", data["breath_candidates"]),
        ):
            for r in events:
                regions.append(
                    {
                        "id": ident(),
                        "type": kind,
                        "startMs": round(r["start"] * 1000),
                        "endMs": round(r["end"] * 1000),
                        "rmsDb": r.get("mean_dbfs"),
                        "verification": "unverified",
                        "note": "Acoustic candidate; listen independently before verification.",
                    }
                )
        regions.sort(key=lambda r: r["startMs"])
        breaths = [r for r in regions if r["type"] == "candidate_breath"]
        breath_rms = [r["rmsDb"] for r in breaths if r["rmsDb"] is not None]
        m = data["metrics"]
        report = {
            "id": ident(),
            "title": title,
            "sourceType": source,
            "modelOrSpeaker": "Private recording",
            "language": language,
            "durationMs": round(data["duration_seconds"] * 1000),
            "sampleRateHz": rate,
            "channels": ch,
            "checksumSha256": digest(raw),
            "metrics": {
                "pitchMeanHz": avg(pitches),
                "pitchRangeHz": [min(pitches), max(pitches)]
                if pitches
                else [None, None],
                "pitchStdHz": round(statistics.pstdev(pitches), 3)
                if len(pitches) >= 2
                else None,
                "speakingRateSps": None,
                "speechToSilenceRatio": round(
                    (1 - m["silence_ratio"]) / m["silence_ratio"], 3
                )
                if m["silence_ratio"] > 0
                else None,
                "pauseCount": m["pause_count"],
                "meanPauseMs": round(m["mean_pause_seconds"] * 1000)
                if m["mean_pause_seconds"] is not None
                else None,
                "candidateBreathCount": len(breaths),
                "meanBreathMs": round(m["mean_candidate_breath_seconds"] * 1000)
                if m["mean_candidate_breath_seconds"] is not None
                else None,
                "breathIntensityStdDb": round(statistics.pstdev(breath_rms), 3)
                if len(breath_rms) >= 2
                else None,
                "rmsDb": rms,
                "clippingEvents": round(clip * len(native) * ch),
                "snrEstimateDb": None,
            },
            "waveformPeaks": [
                max(abs(x["min"]), abs(x["max"])) for x in data["waveform"]
            ],
            "pitchContourHz": [x["hz"] or 0 for x in data["pitch"]],
            "energyContourDb": [x["dbfs"] for x in data["energy"]],
            "regions": regions,
            "transcript": transcript,
            "warnings": data["warnings"],
            "signalModel": signal,
            "analysisVersion": data["version"],
            "spectrogram": data["spectrogram"],
            "createdAt": now(),
            "rightsAttested": True,
            "rightsScope": "Private analysis only; user attestation, not independent verification.",
        }
        return report, data
    finally:
        SLOT.release()


def verified_recording(row):
    """Validate the retained PCM and report digest before serving or using it."""
    report = json.loads(row["report"])
    raw = bytes(row["wav"])
    if (
        not report.get("rightsAttested")
        or digest(raw) != row["digest"]
        or report.get("checksumSha256") != row["digest"]
    ):
        raise HTTPException(
            409, "Recording bytes or rights no longer match the stored evidence."
        )
    return report, raw


def get_audio(db, owner, sid, raw=False):
    with db.connect() as c:
        row = c.execute(
            "SELECT wav,digest,report,measurement FROM audio WHERE id=? AND owner=?",
            (sid, owner),
        ).fetchone()
    if not row:
        raise LookupError("Recording not found.")
    report, pcm = verified_recording(row)
    return pcm if raw else (report, json.loads(row["measurement"]))


def store_audio(
    db, owner, raw, report, data, dataset=None, *, run_id=None, tts_receipt=None
):
    with db.connect(write=True) as c:
        if (
            dataset
            and not c.execute(
                "SELECT 1 FROM datasets WHERE id=? AND owner=?", (dataset, owner)
            ).fetchone()
        ):
            raise LookupError("Dataset not found.")
        count, total = c.execute(
            "SELECT count(*),coalesce(sum(length(wav)),0) FROM audio WHERE owner=?",
            (owner,),
        ).fetchone()
        if count >= 200 or total + len(raw) > 256 * 1024 * 1024:
            raise ValueError("Private audio storage limit reached.")
        if (
            dataset
            and c.execute(
                "SELECT 1 FROM audio WHERE owner=? AND dataset=? AND digest=?",
                (owner, dataset, report["checksumSha256"]),
            ).fetchone()
        ):
            raise ValueError("Duplicate audio checksum in this dataset.")
        c.execute(
            "INSERT INTO audio VALUES(?,?,?,?,?,?,?,?)",
            (
                report["id"],
                owner,
                dataset,
                report["checksumSha256"],
                raw,
                dumps(report),
                dumps(data),
                now(),
            ),
        )
        if run_id:
            updated = c.execute(
                "UPDATE research_runs SET sample_id=?,audio_digest=?,tts_receipt=?,stage='tts_saved',updated=? WHERE id=? AND owner=? AND stage='tts_started'",
                (
                    report["id"],
                    report["checksumSha256"],
                    dumps(tts_receipt),
                    now(),
                    run_id,
                    owner,
                ),
            )
            if updated.rowcount != 1:
                raise ValueError("Research run state changed; recording not stored.")
        if dataset:
            c.execute(
                "UPDATE datasets SET version=version+1 WHERE id=? AND owner=?",
                (dataset, owner),
            )
    return report


def list_audio(db, owner):
    with db.connect() as c:
        return [
            json.loads(r["report"])
            for r in c.execute(
                "SELECT report FROM audio WHERE owner=? ORDER BY created DESC,id",
                (owner,),
            )
        ]


def reviewed_breaths(report):
    return [
        {
            "id": r["id"],
            "sample_id": report["id"],
            "start_seconds": r["startMs"] / 1000,
            "end_seconds": r["endMs"] / 1000,
            "label": {
                "verified_breath": "verified",
                "rejected_silence": "rejected",
            }.get(r["verification"], "unresolved"),
            "scope": "User listening attestation; no independent reviewer verification claimed.",
        }
        for r in report["regions"]
        if r["type"] == "candidate_breath" and r["verification"] != "unverified"
    ]
