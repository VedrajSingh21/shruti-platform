"""Persist measured reference profiles; neither identify nor clone a speaker."""

import json
import math

import numpy as np
from fastapi import HTTPException

from ..audio_library import store
from ..comparison_lab.contracts import Input, Run
from ..comparison_lab.service import snapshot
from ..db import digest, dumps, ident, now
from ..foundation.capabilities import registry
from ..studio.service import verify_draft
from ..transcription import versions
from ..voice_anatomy.service import analyze_asset


def owned(c, uid, pid, active=True):
    row = c.execute(
        "SELECT * FROM voice_reference_profiles WHERE id=? AND owner=?", (pid, uid)
    ).fetchone()
    if not row or (active and row["archived"]):
        raise HTTPException(404, "Voice reference profile not found.")
    return dict(row)


def checked(row):
    if digest(row["payload"]) != row["checksum"]:
        raise HTTPException(409, "Stored voice profile evidence integrity mismatch.")
    return json.loads(row["payload"])


def references(c, uid, pid):
    owned(c, uid, pid)
    items = []
    for r in c.execute(
        "SELECT * FROM voice_profile_references WHERE profile_id=? AND owner=? AND revoked_at IS NULL ORDER BY created_at,id",
        (pid, uid),
    ):
        a = store.owned(c, uid, r["asset_id"], r["workspace_id"])
        store.verify_version(c, a)
        if a["checksum"] != r["checksum"]:
            raise HTTPException(409, "Reference recording checksum mismatch.")
        items.append(
            {
                "id": r["id"],
                "asset_id": a["id"],
                "checksum": a["checksum"],
                "display_name": a["display_name"],
                "version": a["version"],
                "workspace_id": a["workspace"],
                "duration_ms": a["duration_ms"],
                "sample_rate": a["sample_rate"],
                "channels": a["channels"],
                "created_at": r["created_at"],
                **json.loads(r["metadata"]),
            }
        )
    return items


def reference_assets(c, uid, pid):
    return [
        {
            k: r[k]
            for k in ("asset_id", "checksum", "display_name", "version", "workspace_id")
        }
        for r in references(c, uid, pid)
    ]


def comparison_profile(c, uid, pid):
    row = owned(c, uid, pid)
    return {
        "id": pid,
        "name": row["name"],
        "items": [
            {
                "sample_id": r["asset_id"],
                "title": r["display_name"],
                "sample_sha": r["checksum"],
                "library_asset": {
                    "id": r["asset_id"],
                    "display_name": r["display_name"],
                    "version": r["version"],
                },
            }
            for r in reference_assets(c, uid, pid)
        ],
    }


def version(c, uid, pid):
    row = owned(c, uid, pid, active=False)
    payload = dumps(
        {
            "name": row["name"],
            "language": row["language"],
            "speaker_description": row["speaker_description"],
            "purpose": row["purpose"],
            "archived": bool(row["archived"]),
            "references": [
                {
                    k: r[k]
                    for k in (
                        "id",
                        "asset_id",
                        "checksum",
                        "workspace_id",
                        "metadata",
                        "revoked_at",
                        "revoke_reason",
                        "created_at",
                    )
                }
                for r in c.execute(
                    "SELECT * FROM voice_profile_references WHERE profile_id=? AND owner=? ORDER BY created_at,id",
                    (pid, uid),
                )
            ],
        }
    )
    c.execute(
        "INSERT INTO voice_profile_versions VALUES(?,?,?,?,?)",
        (pid, row["version"], payload, digest(payload), now()),
    )


def bump(c, uid, pid):
    c.execute(
        "UPDATE voice_reference_profiles SET version=version+1,updated_at=? WHERE id=? AND owner=?",
        (now(), pid, uid),
    )
    version(c, uid, pid)


def list_profiles(c, uid):
    return {
        "items": [
            dict(r)
            for r in c.execute(
                "SELECT id,name,language,speaker_description,purpose,version,created_at,updated_at FROM voice_reference_profiles WHERE owner=? AND archived=0 ORDER BY updated_at DESC LIMIT 200",
                (uid,),
            )
        ]
    }


def create_profile(c, uid, body):
    if (
        c.execute(
            "SELECT count(*) FROM voice_reference_profiles WHERE owner=?", (uid,)
        ).fetchone()[0]
        >= 200
    ):
        raise HTTPException(409, "Voice reference profile limit reached.")
    pid, ts = ident(), now()
    c.execute(
        "INSERT INTO voice_reference_profiles VALUES(?,?,?,?,?,?,1,0,?,?)",
        (
            pid,
            uid,
            body.name,
            body.language,
            body.speaker_description,
            body.purpose,
            ts,
            ts,
        ),
    )
    version(c, uid, pid)
    return detail(c, uid, pid)


def detail(c, uid, pid):
    row = owned(c, uid, pid)
    revs = [
        dict(r)
        for r in c.execute(
            "SELECT version,checksum,created_at FROM voice_profile_versions WHERE profile_id=? ORDER BY version DESC",
            (pid,),
        )
    ]
    analyses = [
        {
            "id": r["id"],
            "version": r["version"],
            "created_at": r["created_at"],
            "checksum": r["checksum"],
            **(checked(r) if r["version"] == row["version"] else {"stale": True}),
        }
        for r in c.execute(
            "SELECT * FROM voice_profile_analyses WHERE profile_id=? ORDER BY created_at DESC LIMIT 30",
            (pid,),
        )
    ]
    presets = [
        {
            "id": r["id"],
            "version": r["version"],
            "checksum": r["checksum"],
            **checked(r),
        }
        for r in c.execute(
            "SELECT * FROM voice_profile_presets WHERE profile_id=? ORDER BY created_at DESC LIMIT 100",
            (pid,),
        )
    ]
    return {
        "id": pid,
        **{
            k: row[k]
            for k in (
                "name",
                "language",
                "speaker_description",
                "purpose",
                "version",
                "created_at",
                "updated_at",
            )
        },
        "references": references(c, uid, pid),
        "versions": revs,
        "analyses": analyses,
        "presets": presets,
        "comparisons": [
            dict(r)
            for r in c.execute(
                "SELECT id,version,report_id,created_at FROM voice_profile_comparisons WHERE profile_id=? AND version=? ORDER BY created_at DESC",
                (pid, row["version"]),
            )
        ],
        "limitations": "Authorized reference measurements only. Limited recordings do not characterize a whole voice. No voice cloning or identity determination.",
    }


def attach(c, uid, pid, body):
    owned(c, uid, pid)
    a = store.owned(c, uid, body.asset_id)
    store.verify_version(c, a)
    if a["declared_source"] != "human_reference" or a["source_type"] in {
        "provider_generated",
        "processed",
    }:
        raise HTTPException(
            422,
            "Choose an authorized original human-reference recording, not generated or processed audio.",
        )
    ref = references(c, uid, pid)
    if len(ref) >= 20:
        raise HTTPException(422, "Maximum 20 active reference recordings per profile.")
    if any(r["checksum"] == a["checksum"] for r in ref):
        raise HTTPException(409, "This exact recording is already a reference.")
    if body.transcript_id:
        tr, req = versions.verified_source(c, uid, body.transcript_id)
        revision = versions.revision(c, tr, body.transcript_version)
        if (
            req["source_asset"] != a["id"]
            or req["source_sha"] != a["checksum"]
            or revision["kind"] not in {"provider_original", "human_corrected"}
        ):
            raise HTTPException(
                422,
                "Choose an exact original or human-corrected transcript of this recording.",
            )
    meta = body.model_dump(mode="json", exclude={"asset_id"})
    c.execute(
        "INSERT INTO voice_profile_references VALUES(?,?,?,?,?,?,?,NULL,NULL,?)",
        (ident(), pid, uid, a["workspace"], a["id"], a["checksum"], dumps(meta), now()),
    )
    bump(c, uid, pid)
    return detail(c, uid, pid)


def distribution(values):
    v = [float(x) for x in values if isinstance(x, (int, float)) and math.isfinite(x)]
    return (
        {
            "count": len(v),
            "p10": round(float(np.percentile(v, 10)), 3),
            "median": round(float(np.median(v)), 3),
            "p90": round(float(np.percentile(v, 90)), 3),
        }
        if v
        else {"count": 0, "p10": None, "median": None, "p90": None}
    )


def analyze(db, settings, uid, pid):
    with db.connect() as c:
        row = owned(c, uid, pid)
        if (
            c.execute(
                "SELECT count(*) FROM voice_profile_analyses WHERE profile_id=?", (pid,)
            ).fetchone()[0]
            >= 100
        ):
            raise HTTPException(409, "Reference analysis history limit reached.")
        refs = references(c, uid, pid)
    if not refs:
        raise HTTPException(422, "Add consented reference recordings before analysis.")
    results = []
    for r in refs:
        a = analyze_asset(
            db,
            settings,
            uid,
            r["asset_id"],
            r["transcript_id"],
            r["transcript_version"],
        )
        if a["asset_checksum"] != r["checksum"]:
            raise HTTPException(409, "Reference changed during analysis.")
        results.append(a)
    summaries = [a["summary"] for a in results]
    fields = (
        "speaking_rate_wpm",
        "pitch_median_hz",
        "pitch_p10_hz",
        "pitch_p90_hz",
        "pitch_sd_hz",
        "pause_duration_median_ms",
        "pause_duration_sd_ms",
        "pause_fraction",
        "breath_candidate_duration_median_ms",
        "breath_candidate_duration_sd_ms",
        "breath_candidate_spacing_median_ms",
        "breath_candidate_spacing_sd_ms",
        "breath_candidate_rms_median_dbfs",
        "breath_candidate_rms_sd_dbfs",
        "breath_candidate_count_per_minute",
        "rms_dbfs",
        "integrated_lufs",
        "loudness_range_lu",
        "peak_dbfs",
        "duration_ms",
        "pause_duration_ms",
        "breath_candidate_duration_ms",
        "clipping_fraction",
    )
    events = [e for a in results for e in a["events"]]
    breaths = [e for e in events if e["kind"] == "candidate_breath"]
    pauses = [e for e in events if e["kind"] == "silence" and e["duration_ms"] >= 120]
    reference_rate = float(np.median([r["sample_rate"] for r in refs]))
    recommendations = [
        {
            "model": model,
            "language": row["language"],
            "sample_rate": min(
                spec["sample_rates"],
                key=lambda rate: (abs(rate - reference_rate), rate),
            ),
            "reference_median_native_hz": reference_rate,
            "reason": "Closest supported native output sample rate to the median original reference rate. This is a technical format preference, not speaker matching. No pace, voice, pitch or loudness inferred.",
        }
        for model, spec in registry(settings)["speech_generation"]["models"].items()
        if row["language"] in spec["languages"] and spec.get("sample_rates")
    ]
    payload = {
        "production_format_suggestions": recommendations,
        "reference_recordings": len(results),
        "total_duration_ms": sum(s["duration_ms"] for s in summaries),
        "recording_distributions": {
            k: distribution([s.get(k) for s in summaries]) for k in fields
        },
        "pause_region_duration_ms": distribution([e["duration_ms"] for e in pauses]),
        "candidate_breath_region_duration_ms": distribution(
            [e["duration_ms"] for e in breaths]
        ),
        "candidate_breath_region_rms_dbfs": distribution(
            [e.get("rms_dbfs") for e in breaths]
        ),
        "measured_recordings": [
            {
                "asset_id": a["asset_id"],
                "asset_checksum": a["asset_checksum"],
                "analysis_id": a["id"],
                "algorithm_version": a["algorithm_version"],
                "summary": a["summary"],
            }
            for a in results
        ],
        "truncated_event_lists": sum(
            bool(s.get("event_display_truncated")) for s in summaries
        ),
        "speaking_rate_coverage": sum(
            s["speaking_rate_wpm"] is not None for s in summaries
        ),
        "notes": "Recording distributions include descriptive full-timeline v2 variation; pooled event distributions are across retained displayed detections and may be truncated. Not a speaker identity model. Breath candidates are experimental. Null measurements are not substituted.",
    }
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if owned(c, uid, pid)["version"] != row["version"]:
            raise HTTPException(
                409,
                "Profile changed during measurement; rerun with current references.",
            )
        raw = dumps(payload)
        aid = ident()
        c.execute(
            "INSERT INTO voice_profile_analyses VALUES(?,?,?,?,?,?)",
            (aid, pid, row["version"], raw, digest(raw), now()),
        )
    return {"id": aid, "version": row["version"], **payload}


def preset_for(c, uid, pid, preset_id):
    row = owned(c, uid, pid)
    r = c.execute(
        "SELECT * FROM voice_profile_presets WHERE profile_id=? AND id=?",
        (pid, preset_id),
    ).fetchone()
    if not r:
        raise HTTPException(404, "Production preset not found.")
    if r["version"] != row["version"]:
        raise HTTPException(
            409, "Preset references an earlier profile version. Save a new preset."
        )
    return {
        k: v
        for k, v in checked(r).items()
        if k
        in {"model", "voice", "language", "pace", "pitch", "loudness", "sample_rate"}
    }


def save_preset(c, settings, uid, pid, body):
    row = owned(c, uid, pid)
    if (
        c.execute(
            "SELECT count(*) FROM voice_profile_presets WHERE profile_id=?", (pid,)
        ).fetchone()[0]
        >= 100
    ):
        raise HTTPException(409, "Production preset limit reached.")
    data = body.model_dump(mode="json")
    verify_draft(
        settings,
        {
            "title": body.name,
            "model": body.model,
            "sample_rate": body.sample_rate,
            "segments": [
                {
                    "text": "a",
                    **{
                        k: data[k]
                        for k in ("voice", "language", "pace", "pitch", "loudness")
                    },
                }
            ],
        },
    )
    data["note"] = (
        "User-selected provider-supported preset; not a synthesized clone or measured voice identity."
    )
    raw = dumps(data)
    preset_id = ident()
    c.execute(
        "INSERT INTO voice_profile_presets VALUES(?,?,?,?,?,?)",
        (preset_id, pid, row["version"], raw, digest(raw), now()),
    )
    return {"id": preset_id, "version": row["version"], **data}


def supported_models(settings):
    return registry(settings)["speech_generation"]["models"]


def compare(db, settings, uid, pid, body):
    with db.connect() as c:
        row = owned(c, uid, pid)
        refs = {r["id"]: r for r in references(c, uid, pid)}
        if len(set(body.reference_ids)) != len(body.reference_ids) or not all(
            r in refs for r in body.reference_ids
        ):
            raise HTTPException(422, "Select distinct active consented references.")
        inputs = [Input(asset_id=body.asset_id)] + [
            Input(
                asset_id=refs[r]["asset_id"],
                transcript_id=refs[r]["transcript_id"],
                transcript_version=refs[r]["transcript_version"],
                profile_id=pid,
            )
            for r in body.reference_ids
        ]
    report = snapshot(
        db,
        settings,
        uid,
        Run(
            inputs=inputs,
            mode="other",
            title="Reference profile comparison",
            notes="Actual recording measurements; no biometric similarity or cloning score.",
        ),
    )
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if owned(c, uid, pid)["version"] != row["version"]:
            raise HTTPException(409, "Reference profile changed during comparison.")
        cid = ident()
        c.execute(
            "INSERT INTO voice_profile_comparisons VALUES(?,?,?,?,?)",
            (cid, pid, row["version"], report["id"], now()),
        )
    return {"id": cid, "profile_version": row["version"], "report": report}
