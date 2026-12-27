"""Combine only real, validated provider responses; preserve raw chunk references."""

import json

from fastapi import HTTPException

from ..audio_library.store import owned as owned_audio
from ..audio_library.store import verify_version
from ..db import digest, dumps, ident, now
from ..foundation.assets import read
from ..foundation.jobs import owned as owned_job
from .service import frame_ms, parts
from .versions import check_cues, save_version


def cue(text, start, end, speaker=None, provenance="provider_segment"):
    return {
        "text": text,
        "start_ms": start,
        "end_ms": end,
        "speaker": speaker,
        "provenance": provenance,
    }


def offset(value, start):
    return None if value is None else round(start + value * 1000)


def word_cues(words):
    """Group actual word times into readable cues without inventing boundaries."""
    result = []
    group = []

    def flush():
        if group:
            result.append(
                cue(
                    " ".join(x["text"] for x in group),
                    group[0]["start_ms"],
                    max(x["end_ms"] for x in group),
                    provenance="derived_from_provider_words",
                )
            )
            group.clear()

    for word in words:
        if word["start_ms"] is None or word["end_ms"] is None:
            flush()
            result.append(
                cue(word["text"], None, None, provenance="provider_word_untimed")
            )
            continue
        if group and (
            len(group) >= 12
            or word["end_ms"] - group[0]["start_ms"] > 5000
            or word["start_ms"] - group[-1]["end_ms"] > 1000
        ):
            flush()
        group.append(word)
    flush()
    return result


def combine(c, row):
    asset = owned_audio(c, row["owner"], row["source_asset"], row["workspace"])
    verify_version(c, asset)
    if (
        asset["checksum"] != row["source_sha"]
        or asset["analysis_checksum"] != row["analysis_sha"]
    ):
        raise HTTPException(409, "Audio source checksum mismatch.")
    original = []
    cues = []
    words = []
    responses = []
    detected = []
    cfg = json.loads(row["configuration"])
    previous = 0
    for part in parts(c, row):
        if part["start_frame"] != previous or part["end_frame"] <= previous:
            raise HTTPException(409, "Transcription chunk order mismatch.")
        previous = part["end_frame"]
        job = owned_job(c, row["owner"], part["job"])
        if (
            job["workspace"] != row["workspace"]
            or job["operation"] != "speech_recognition"
            or job["status"] != "completed"
            or not job["output_ref"]
        ):
            raise HTTPException(409, "Transcription part is not completed.")
        _, job_input = read(c, row["owner"], job["input_ref"], row["workspace"])
        inp = json.loads(job_input)
        sha = inp.pop("input_asset_sha256", None)
        if (
            digest(dumps(inp)) != job["fingerprint"]
            or inp.get("asset_id") != part["input_asset"]
        ):
            raise HTTPException(409, "Transcription job inputs changed.")
        for key in (
            "mode",
            "language",
            "timestamp_granularity",
            "batch",
            "diarization",
            "num_speakers",
        ):
            if (
                inp.get(key, False if key in ("batch", "diarization") else None)
                != cfg[key]
            ):
                raise HTTPException(409, "Transcription settings mismatch.")
        source, _ = read(c, row["owner"], part["input_asset"], row["workspace"])
        mapping = c.execute(
            "SELECT shared_asset FROM transcription_chunks WHERE source_asset=? AND analysis_sha=? AND start_frame=? AND end_frame=?",
            (
                row["source_asset"],
                row["analysis_sha"],
                part["start_frame"],
                part["end_frame"],
            ),
        ).fetchone()
        if (
            source["checksum"] != sha
            or not mapping
            or mapping[0] != part["input_asset"]
            or source["source_ref"]
            != row["source_asset"]
            + ":"
            + str(part["start_frame"])
            + ":"
            + str(part["end_frame"])
        ):
            raise HTTPException(409, "Transcription analysis chunk changed.")
        output, raw = read(c, row["owner"], job["output_ref"], row["workspace"])
        if (
            output["origin"] != "provider_output"
            or output["source_ref"] != job["id"]
            or output["kind"] != "transcript"
        ):
            raise HTTPException(409, "Transcript result provenance mismatch.")
        data = json.loads(raw)
        start = frame_ms(part["start_frame"])
        end = frame_ms(part["end_frame"])
        original.append(data["transcript"])
        if data.get("language_code"):
            detected.append(data["language_code"])
        responses.append(
            {
                "job_id": job["id"],
                "output_asset_id": output["id"],
                "checksum": output["checksum"],
                "start_ms": start,
                "end_ms": end,
                "provider_request_id_digest": data.get("provider_request_id_digest"),
                "language_code": data.get("language_code"),
                "language_probability": data.get("language_probability")
                if "language_probability" in data
                else None,
                "receipt": json.loads(job["receipt"]) if job["receipt"] else None,
                "timing_adjustments": [
                    {"field": field, "index": i, **item["timing_adjustment"]}
                    for field in ("segments", "words")
                    for i, item in enumerate(data.get(field, []))
                    if "timing_adjustment" in item
                ],
            }
        )
        w = [
            {
                "text": x["text"],
                "start_ms": offset(x["start"], start),
                "end_ms": offset(x["end"], start),
                "chunk": part["ordinal"],
            }
            for x in data.get("words", [])
        ]
        words.extend(w)
        count = len(cues)
        if data.get("diarized_transcript", {}).get("entries"):
            cues.extend(
                cue(
                    e["transcript"],
                    offset(e["start_time_seconds"], start),
                    offset(e["end_time_seconds"], start),
                    e["speaker_id"],
                    "provider_diarization",
                )
                for e in data["diarized_transcript"]["entries"]
            )
        elif data.get("segments"):
            cues.extend(
                cue(
                    e["text"], offset(e["start"], start), offset(e["end"], start),
                    provenance="provider_segment_boundary_clamped"
                    if e.get("timing_adjustment") else "provider_segment",
                )
                for e in data["segments"]
            )
        elif w:
            cues.extend(word_cues(w))
        elif data.get("timestamps", {}).get("words"):
            legacy = data["timestamps"]
            cues.extend(
                cue(
                    t,
                    offset(a, start),
                    offset(b, start),
                    provenance="provider_legacy_segment",
                )
                for t, a, b in zip(
                    legacy["words"],
                    legacy["start_time_seconds"],
                    legacy["end_time_seconds"],
                )
            )
        if len(cues) == count:
            # Exact text remains readable but explicitly untimed, never
            # substitute the enclosing chunk extent as a speech cue.
            cues.append(
                cue(data["transcript"], None, None, provenance="provider_untimed")
            )
    if (
        digest(
            dumps(
                {
                    "configuration": cfg,
                    "source": row["source_sha"],
                    "analysis": row["analysis_sha"],
                    "frames": previous,
                }
            )
        )
        != row["fingerprint"]
        or frame_ms(previous) != row["duration_ms"]
        or not original
    ):
        raise HTTPException(409, "Transcription source coverage mismatch.")
    check_cues(cues, row["duration_ms"])
    language = (
        "en"
        if cfg["mode"] == "translate"
        else (detected[0] if detected and len(set(detected)) == 1 else None)
    )
    return {
        "kind": "provider_original",
        "language": language,
        "title": asset["display_name"][:120],
        "text": "\n".join(original),
        "words": words,
        "cues": cues,
        "metadata": {
            "model": "saaras:v4",
            "mode": cfg["mode"],
            "source_language_selection": cfg["language"],
            "provider_parts": responses,
            "transport": "batch" if cfg["batch"] else "rest_chunks",
            "timing_scope": "Actual provider timestamps; word cues use returned boundaries. Tiny EOF rounding adjustments are explicitly recorded with the original value. Missing timings remain null.",
            "detected_languages": sorted(set(detected)),
        },
    }


def reconcile_one(db, settings):
    with db.connect(write=True) as c:
        row = c.execute("""SELECT r.* FROM transcription_requests r WHERE r.materialization_error IS NULL
                            AND NOT EXISTS(SELECT 1 FROM transcripts t WHERE t.request=r.id)
                            AND EXISTS(SELECT 1 FROM transcription_parts p WHERE p.request=r.id)
                            AND NOT EXISTS(SELECT 1 FROM transcription_parts p JOIN shared_jobs j ON j.id=p.job WHERE p.request=r.id AND j.status!='completed')
                            ORDER BY r.created,r.id LIMIT 1""").fetchone()
        if not row:
            return False
        c.execute("SAVEPOINT transcript_assembly")
        try:
            payload = combine(c, dict(row))
            tid = ident()
            ts = now()
            c.execute(
                "INSERT INTO transcripts VALUES(?,?,?,?,?,?,?)",
                (tid, row["id"], row["owner"], row["workspace"], 1, ts, ts),
            )
            save_version(c, tid, 1, None, payload)
        except (HTTPException, ValueError, KeyError, TypeError):
            c.execute("ROLLBACK TO transcript_assembly")
            c.execute("RELEASE transcript_assembly")
            c.execute(
                "UPDATE transcription_requests SET materialization_error='transcript_materialization_failed' WHERE id=?",
                (row["id"],),
            )
        else:
            c.execute("RELEASE transcript_assembly")
        return True
