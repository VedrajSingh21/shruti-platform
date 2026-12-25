"""Descriptive drift over ordered, user-attested contiguous audio segments."""

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from .api import experiment
from .audio import get_audio
from .auth import require_user

router = APIRouter(prefix="/api/v1/research")
User = Depends(require_user)


class OrderedAudio(BaseModel):
    sample_ids: list[str] = Field(min_length=2, max_length=32)
    contiguous_order_confirmed: Literal[True]


def slope(points):
    if len(points) < 2:
        return None
    x = sum(p[0] for p in points) / len(points)
    y = sum(p[1] for p in points) / len(points)
    denominator = sum((p[0] - x) ** 2 for p in points)
    return (
        round(sum((a - x) * (b - y) for a, b in points) / denominator * 60, 4)
        if denominator
        else None
    )


@router.post("/longform")
def longform(body: OrderedAudio, request: Request, user=User):
    db = request.app.state.db
    uid = user["id"]
    if len(set(body.sample_ids)) != len(body.sample_ids):
        raise ValueError("Select distinct contiguous chunks.")
    offset = 0.0
    segments = []
    pitches = []
    levels = []
    hashes = set()
    sources = set()
    for sid in body.sample_ids:
        a, m = get_audio(db, uid, sid)
        if a["checksumSha256"] in hashes:
            raise ValueError("Duplicate audio cannot be a new contiguous chunk.")
        hashes.add(a["checksumSha256"])
        sources.add((a["sourceType"], a["sampleRateHz"], a["channels"], a["language"]))
        duration = m["duration_seconds"]
        metric = m["metrics"]
        mid = offset + duration / 2
        pitch = metric["median_pitch_hz"]
        rms = metric["rms_dbfs"]
        if pitch is not None:
            pitches.append((mid, pitch))
        if rms is not None:
            levels.append((mid, rms))
        segments.append(
            {
                "sample_id": sid,
                "sha256": a["checksumSha256"],
                "start_seconds": round(offset, 5),
                "end_seconds": round(offset + duration, 5),
                "median_pitch_hz": pitch,
                "rms_dbfs": rms,
                "pause_count": metric["pause_count"],
                "mean_pause_seconds": metric["mean_pause_seconds"],
                "candidate_breath_count": metric["candidate_breath_count"],
            }
        )
        offset += duration
    if len(sources) != 1:
        raise ValueError(
            "Chunks must share declared source, language, channel count and sample rate."
        )
    result = {
        "duration_seconds": round(offset, 4),
        "segments": segments,
        "pitch_hz_per_minute": slope(pitches),
        "rms_dbfs_per_minute": slope(levels),
        "order": "User-attested contiguous sequence; no inferred ordering.",
        "scope": "Descriptive linear trend over per-chunk medians, not a naturalness or speaking-rate score.",
    }
    return experiment(
        db,
        uid,
        "longform",
        "Ordered long-form consistency",
        "Measured drift across user-attested ordered chunks.",
        result,
        longform=result,
    )
