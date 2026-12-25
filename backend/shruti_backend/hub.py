"""Dataset curation, manifest versioning, and reproducible technical validation."""

import json
import sqlite3
import threading
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .acoustics import _pcm_chunks
from .api import DatasetInput
from .auth import require_user
from .db import digest, dumps, ident, now

router = APIRouter(prefix="/api/v1")
User = Depends(require_user)
VALIDATION_SLOT = threading.BoundedSemaphore(1)


def owned_dataset(c, uid, did):
    row = c.execute(
        "SELECT * FROM datasets WHERE owner=? AND id=?", (uid, did)
    ).fetchone()
    if not row:
        raise LookupError("Dataset not found")
    return row


def manifest(c, uid, did, verify=False):
    d = owned_dataset(c, uid, did)
    items = []
    issues = []
    seen = set()
    rates = set()
    for row in c.execute(
        "SELECT id,digest,report,created"
        + (",wav" if verify else "")
        + " FROM audio WHERE owner=? AND dataset=? ORDER BY id",
        (uid, did),
    ):
        report = json.loads(row["report"])
        item = {
            "id": row["id"],
            "title": report["title"],
            "sha256": row["digest"],
            "duration_ms": report["durationMs"],
            "sample_rate_hz": report["sampleRateHz"],
            "channels": report["channels"],
            "language": report["language"],
            "source_type": report["sourceType"],
            "rights_attested": report.get("rightsAttested", False),
            "transcript_present": bool(report.get("transcript", "").strip()),
            "clipped_samples": report["metrics"]["clippingEvents"],
            "analysis_version": report.get("analysisVersion"),
            "created": row["created"],
        }
        items.append(item)
        rates.add(item["sample_rate_hz"])
        if row["digest"] in seen:
            issues.append({"sample_id": row["id"], "issue": "duplicate_checksum"})
        seen.add(row["digest"])
        if not item["rights_attested"]:
            issues.append(
                {"sample_id": row["id"], "issue": "missing_rights_attestation"}
            )
        if not item["transcript_present"]:
            issues.append({"sample_id": row["id"], "issue": "missing_transcript"})
        if item["clipped_samples"]:
            issues.append({"sample_id": row["id"], "issue": "clipping_detected"})
        if verify:
            raw = bytes(row["wav"])
            if (
                digest(raw) != row["digest"]
                or report.get("checksumSha256") != row["digest"]
            ):
                issues.append({"sample_id": row["id"], "issue": "checksum_mismatch"})
            try:
                rate, ch, bits, pcm = _pcm_chunks(raw)
                frames = len(pcm) // (ch * (bits // 8))
                if (
                    rate != item["sample_rate_hz"]
                    or ch != item["channels"]
                    or abs(round(frames / rate * 1000) - item["duration_ms"]) > 1
                ):
                    issues.append(
                        {"sample_id": row["id"], "issue": "pcm_metadata_mismatch"}
                    )
            except ValueError:
                issues.append({"sample_id": row["id"], "issue": "invalid_pcm"})
    if len(rates) > 1:
        issues.append({"sample_id": None, "issue": "mixed_sample_rates"})
    return {
        "dataset": {
            "id": did,
            "name": d["name"],
            "category": d["category"],
            "language": d["language"],
            "license_note": d["license"],
            "version": d["version"],
            "visibility": "Private",
        },
        "samples": items,
        "issues": issues,
        "verification": "raw PCM and SHA-256 checked" if verify else "metadata only",
        "scope": "Technical validation only; consent and speech correctness are not independently verified.",
    }


@router.get("/datasets/{did}")
def detail(did: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        report = manifest(c, user["id"], did)
        report["revisions"] = [
            dict(r)
            for r in c.execute(
                "SELECT id,version,manifest_digest,created FROM dataset_revisions WHERE owner=? AND dataset=? ORDER BY version DESC",
                (user["id"], did),
            )
        ]
    return report


@router.post("/datasets/{did}/update")
def update(did: str, body: DatasetInput, request: Request, user=User):
    if not body.name.strip() or not body.license.strip():
        raise ValueError("Dataset name and license note required.")
    with request.app.state.db.connect(write=True) as c:
        owned_dataset(c, user["id"], did)
        try:
            c.execute(
                "UPDATE datasets SET name=?,category=?,language=?,license=?,version=version+1 WHERE owner=? AND id=?",
                (
                    body.name.strip(),
                    body.category,
                    body.language,
                    body.license.strip(),
                    user["id"],
                    did,
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Dataset name already exists.") from None
    return {"updated": True}


class Assign(BaseModel):
    sample_id: str
    dataset_id: str | None
    confirm: Literal[True]


@router.post("/datasets/assign")
def assign(body: Assign, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        row = c.execute(
            "SELECT dataset,digest FROM audio WHERE owner=? AND id=?",
            (uid, body.sample_id),
        ).fetchone()
        if not row:
            raise LookupError("Recording not found.")
        old = row["dataset"]
        if old == body.dataset_id:
            return {"updated": False}
        if body.dataset_id:
            owned_dataset(c, uid, body.dataset_id)
            if c.execute(
                "SELECT 1 FROM audio WHERE owner=? AND dataset=? AND digest=? AND id!=?",
                (uid, body.dataset_id, row["digest"], body.sample_id),
            ).fetchone():
                raise HTTPException(
                    409, "Duplicate recording checksum in target dataset."
                )
        c.execute(
            "UPDATE audio SET dataset=? WHERE owner=? AND id=?",
            (body.dataset_id, uid, body.sample_id),
        )
        for did in (old, body.dataset_id):
            if did:
                c.execute(
                    "UPDATE datasets SET version=version+1 WHERE owner=? AND id=?",
                    (uid, did),
                )
    return {"updated": True}


class Transcript(BaseModel):
    transcript: str = Field(max_length=5000)
    language: str = Field(min_length=2, max_length=32)
    rights_confirmed: Literal[True]


@router.post("/anatomy/samples/{sid}/metadata")
def metadata(sid: str, body: Transcript, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        row = c.execute(
            "SELECT report,dataset FROM audio WHERE owner=? AND id=?", (uid, sid)
        ).fetchone()
        if not row:
            raise LookupError("Recording not found.")
        if c.execute(
            "SELECT 1 FROM research_runs WHERE owner=? AND sample_id=?", (uid, sid)
        ).fetchone():
            raise HTTPException(
                409,
                "Provider transcript is immutable; preserve separate human listening notes.",
            )
        report = json.loads(row["report"])
        report.update(
            {
                "transcript": body.transcript.strip(),
                "language": body.language,
                "rightsAttested": True,
            }
        )
        c.execute(
            "UPDATE audio SET report=? WHERE owner=? AND id=?",
            (dumps(report), uid, sid),
        )
        if row["dataset"]:
            c.execute(
                "UPDATE datasets SET version=version+1 WHERE owner=? AND id=?",
                (uid, row["dataset"]),
            )
    return report


@router.get("/datasets/{did}/validate")
def validate(did: str, request: Request, user=User):
    if not VALIDATION_SLOT.acquire(False):
        raise HTTPException(409, "Another dataset validation is running.")
    try:
        with request.app.state.db.connect() as c:
            result = manifest(c, user["id"], did, verify=True)
            result["manifest_sha256"] = digest(dumps(result))
            result["valid_integrity"] = not any(
                i["issue"]
                in (
                    "checksum_mismatch",
                    "invalid_pcm",
                    "pcm_metadata_mismatch",
                    "duplicate_checksum",
                )
                for i in result["issues"]
            )
        return result
    finally:
        VALIDATION_SLOT.release()


class Snapshot(BaseModel):
    version: int = Field(ge=1)
    confirm: Literal[True]


@router.post("/datasets/{did}/snapshot")
def snapshot(did: str, body: Snapshot, request: Request, user=User):
    if not VALIDATION_SLOT.acquire(False):
        raise HTTPException(409, "Another validation is running.")
    try:
        with request.app.state.db.connect(write=True) as c:
            result = manifest(c, user["id"], did, verify=True)
            if result["dataset"]["version"] != body.version:
                raise HTTPException(409, "Dataset changed; refresh before snapshot.")
            if not result["samples"]:
                raise ValueError("An empty dataset cannot be snapshotted.")
            if any(
                i["issue"]
                in (
                    "checksum_mismatch",
                    "invalid_pcm",
                    "pcm_metadata_mismatch",
                    "duplicate_checksum",
                    "missing_rights_attestation",
                )
                for i in result["issues"]
            ):
                raise HTTPException(
                    409,
                    "Resolve integrity and consent-attestation problems before snapshot.",
                )
            if (
                c.execute(
                    "SELECT count(*) FROM dataset_revisions WHERE owner=? AND dataset=?",
                    (user["id"], did),
                ).fetchone()[0]
                >= 100
            ):
                raise ValueError("Snapshot limit reached.")
            rid = ident()
            hashed = digest(dumps(result))
            try:
                c.execute(
                    "INSERT INTO dataset_revisions VALUES(?,?,?,?,?,?,?)",
                    (rid, did, user["id"], body.version, dumps(result), hashed, now()),
                )
            except sqlite3.IntegrityError:
                raise HTTPException(
                    409, "This version already has an immutable snapshot."
                ) from None
        return {"id": rid, "manifest_sha256": hashed, "manifest": result}
    finally:
        VALIDATION_SLOT.release()


@router.get("/datasets/{did}/snapshots/{rid}")
def get_snapshot(did: str, rid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        row = c.execute(
            "SELECT * FROM dataset_revisions WHERE id=? AND dataset=? AND owner=?",
            (rid, did, user["id"]),
        ).fetchone()
        if not row:
            raise LookupError("Snapshot not found.")
        return {
            "id": rid,
            "version": row["version"],
            "created": row["created"],
            "manifest_sha256": row["manifest_digest"],
            "manifest": json.loads(row["manifest"]),
        }


class ReferenceComparison(BaseModel):
    profile_id: str
    sample_id: str


@router.post("/profiles/compare")
def compare_profile(body: ReferenceComparison, request: Request, user=User):
    """Compare actual measurements to an aggregate, never to a cloned voice."""
    from .api import experiment
    from .audio import avg, get_audio
    from .comparison import compare_audio

    db = request.app.state.db
    uid = user["id"]
    with db.connect() as c:
        row = c.execute(
            "SELECT report FROM profiles WHERE owner=? AND id=?", (uid, body.profile_id)
        ).fetchone()
        if not row:
            raise LookupError("Profile not found.")
        profile = json.loads(row["report"])
    ids = profile["sampleIds"]
    if body.sample_id in ids:
        raise ValueError("Use a held-out recording outside this reference profile.")
    sources = []
    raw_metrics = []
    for sid in ids:
        item, m = get_audio(db, uid, sid)
        raw_metrics.append(m)
        sources.append(
            {
                "id": sid,
                "sha256": item["checksumSha256"],
                "analysis_version": m["version"],
                "sample_rate": m["sample_rate"],
                "channels": m["channels"],
            }
        )
    candidate, measurements = get_audio(db, uid, body.sample_id)
    if candidate["checksumSha256"] in {s["sha256"] for s in sources}:
        raise ValueError("Candidate duplicates a profile recording.")
    keys = set().union(*(m["metrics"].keys() for m in raw_metrics))
    aggregates = {}
    for k in sorted(keys):
        vals = [
            m["metrics"][k]
            for m in raw_metrics
            if isinstance(m["metrics"].get(k), (int, float))
        ]
        if vals:
            aggregates[k] = {"mean": avg(vals), "count": len(vals)}
    aggregate = {
        "kind": "acoustic_reference",
        "sources": sources,
        "metrics": aggregates,
        "duration_seconds": {"mean": avg([m["duration_seconds"] for m in raw_metrics])},
    }
    result = compare_audio(
        aggregate,
        measurements,
        left_label=profile["name"],
        right_label=candidate["title"],
        context={"profile_id": body.profile_id, "candidate_id": body.sample_id},
    )
    return experiment(
        db,
        uid,
        "profile_comparison",
        "Acoustic reference comparison",
        "Measured held-out recording vs reference aggregate; not speaker identity or voice cloning.",
        {
            "profile_id": body.profile_id,
            "sample_id": body.sample_id,
            "source_ids": ids,
            "comparison": result,
        },
        comparison=result,
    )
