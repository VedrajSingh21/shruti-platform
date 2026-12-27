"""Optional measured gain matching on the private mono analysis copies.

This is not audio restoration, clipping repair, or an edit of the originals.
"""

from __future__ import annotations

import array
import io
import math
import sys
import tempfile
import threading
import wave
from pathlib import Path

from fastapi.responses import Response

from ..audio_library import store
from ..db import digest, dumps, ident
from .service import base_report, detail, fail

MAX_SECONDS = 120
MAX_OWNER_BYTES = 128 * 1024 * 1024
SLOTS = threading.BoundedSemaphore(1)


def read(path):
    with wave.open(str(path), "rb") as w:
        if (
            w.getnchannels() != 1
            or w.getsampwidth() != 2
            or w.getframerate() != 16000
            or not 0 < w.getnframes() <= 16000 * MAX_SECONDS
        ):
            fail(
                422,
                "Loudness-matched audition requires a bounded mono analysis recording (up to two minutes).",
            )
        frames = w.readframes(w.getnframes())
        if len(frames) != w.getnframes() * 2:
            fail(409, "Analysis audio is incomplete.")
    return frames


def apply_gain(raw, gain):
    values = array.array("h")
    values.frombytes(raw)
    if sys.byteorder != "little":
        values.byteswap()
    factor = 10 ** (gain / 20)
    for i, value in enumerate(values):
        values[i] = max(-32768, min(32767, round(value * factor)))
    if sys.byteorder != "little":
        values.byteswap()
    output = io.BytesIO()
    with wave.open(output, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(values.tobytes())
    return output.getvalue()


def build(db, settings, uid, cid):
    from ..voice_anatomy.dsp import native_metrics

    detail(db, uid, cid)
    if not SLOTS.acquire(blocking=False):
        fail(429, "Local processed audition worker busy.")
    try:
        with tempfile.TemporaryDirectory(prefix="shruti-comparison-audition-") as tmp:
            items = []
            with db.connect() as c:
                _, p = base_report(c, uid, cid)
                existing = c.execute(
                    "SELECT count(*) FROM comparison_lab_previews WHERE comparison=? AND owner=?",
                    (cid, uid),
                ).fetchone()[0]
                if existing:
                    if existing != len(p["inputs"]):
                        fail(409, "Incomplete processed audition set.")
                    return detail(db, uid, cid)
                for item in p["inputs"]:
                    row = store.owned(c, uid, item["asset_id"])
                    if row["duration_ms"] > MAX_SECONDS * 1000:
                        fail(
                            422,
                            "Loudness-matched audition is limited to two minutes per input. Trim longer recordings as new versions first.",
                        )
                    path = Path(tmp) / f"{item['ordinal']}.wav"
                    store.materialize(c, row["analysis"], path)
                    items.append((item, path, read(path)))
            measurements = [
                native_metrics(settings, path, len(raw) / 32)["integrated_lufs"]
                for _, path, raw in items
            ]
            if any(x is None or not math.isfinite(x) for x in measurements):
                fail(
                    422,
                    "Integrated loudness is unavailable for at least one recording; no matched audition produced.",
                )
            # Lower-only approximation prevents creating clipping with boosted
            # peaks. Measure the resulting audio again; report actual differences.
            target = min(-23.0, *measurements)
            if target <= -65:
                fail(422, "One recording is too quiet for a useful matched audition.")
            completed = []
            for (item, path, raw), before in zip(items, measurements):
                gain = min(0.0, target - before)
                output = apply_gain(raw, gain)
                dest = path.with_name(path.stem + "-matched.wav")
                dest.write_bytes(output)
                after = native_metrics(settings, dest, len(raw) / 32)["integrated_lufs"]
                if after is None or abs(after - target) > 1.5:
                    fail(
                        422,
                        "Actual processed loudness did not converge within 1.5 LU of the target; use original playback.",
                    )
                meta = {
                    "asset_id": item["asset_id"],
                    "ordinal": item["ordinal"],
                    "source_analysis_sha": item["analysis_audio_checksum"],
                    "input_lufs": before,
                    "gain_db": round(gain, 3),
                    "target_lufs": target,
                    "measured_lufs": after,
                    "algorithm": "ebur128-measured-lower-only-gain-v1",
                    "scope": "Processed 16 kHz mono audition copy, not the original. Playback only; original audio and measurements unchanged.",
                }
                completed.append((meta, output))
            # Keep the entire optional set atomic and bounded, never overwrite
            # source assets. No generated/edit versions are created here.
            with db.connect(write=True) as c:
                _, p = base_report(c, uid, cid)
                owner_bytes = c.execute(
                    "SELECT coalesce(sum(size),0) FROM comparison_lab_previews WHERE owner=?",
                    (uid,),
                ).fetchone()[0]
                if (
                    owner_bytes + sum(len(raw) for _, raw in completed)
                    > MAX_OWNER_BYTES
                ):
                    fail(409, "Processed audition storage limit reached.")
                for meta, raw in completed:
                    if (
                        p["inputs"][meta["ordinal"]]["analysis_audio_checksum"]
                        != meta["source_analysis_sha"]
                    ):
                        fail(
                            409,
                            "Audio source changed before processed audition storage.",
                        )
                    c.execute(
                        "INSERT INTO comparison_lab_previews VALUES(?,?,?,?,?,?,?,?,?)",
                        (
                            ident(),
                            cid,
                            uid,
                            meta["ordinal"],
                            dumps(meta),
                            digest(dumps(meta)),
                            len(raw),
                            digest(raw),
                            raw,
                        ),
                    )
        return detail(db, uid, cid)
    finally:
        SLOTS.release()


def stream(db, uid, cid, pid, request):
    with db.connect() as c:
        base_report(c, uid, cid)
        r = c.execute(
            "SELECT * FROM comparison_lab_previews WHERE owner=? AND comparison=? AND id=?",
            (uid, cid, pid),
        ).fetchone()
        if not r:
            fail(404, "Processed audition not found.")
        if digest(r["metadata"]) != r["metadata_sha"]:
            fail(409, "Processed audition metadata integrity mismatch.")
        raw = bytes(r["bytes"])
        if len(raw) != r["size"] or digest(raw) != r["checksum"]:
            fail(409, "Processed audition bytes failed integrity check.")
    etag = '"' + r["checksum"] + '"'
    value = request.headers.get("range")
    if request.headers.get("if-range") not in (None, etag):
        value = None
    start, end, status = store.parse_range(value, len(raw))
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1),
        "Cache-Control": "no-store",
        "ETag": etag,
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'inline; filename="shruti-matched-{pid}.wav"',
    }
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{len(raw)}"
    return Response(
        raw[start : end + 1] if request.method != "HEAD" else b"",
        status_code=status,
        media_type="audio/wav",
        headers=headers,
    )
