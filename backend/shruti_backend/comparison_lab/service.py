"""Owner-scoped immutable comparison reports and append-only listening evidence."""

from __future__ import annotations

import json

from fastapi import HTTPException

from ..audio_library import store
from ..audio_library.bridges import import_recording
from ..db import digest, dumps, ident, now
from ..transcription.versions import revision as transcript_revision
from ..transcription.versions import verified_source
from .measure import ALGORITHM, band_deltas, compare_transcripts, deltas, finite

MAX_REPORTS = 100
MAX_EVENTS = 500
MAX_PAYLOAD = 8 * 1024 * 1024


def fail(status, message):
    raise HTTPException(status, message)


def profile_samples(c, uid, pid):
    if c.execute("SELECT 1 FROM voice_reference_profiles WHERE id=? AND owner=?",(pid,uid)).fetchone():
        from ..voice_profiles.service import comparison_profile
        result=comparison_profile(c,uid,pid)
        result["source"]="library_reference"
        result["scope"]="Select an exact currently authorized owned reference recording; a profile is not a generated voice."
        return result
    row = c.execute(
        "SELECT report FROM profiles WHERE owner=? AND id=?", (uid, pid)
    ).fetchone()
    if not row:
        fail(404, "Voice profile not found.")
    doc = json.loads(row["report"])
    ids = doc.get("sampleIds")
    if not isinstance(ids, list):
        fail(422, "This reference profile has no concrete recording references.")
    assets = []
    for sample in ids[:32]:
        r = c.execute(
            "SELECT id,digest,report FROM audio WHERE owner=? AND id=?", (uid, sample)
        ).fetchone()
        if not r:
            continue
        rep = json.loads(r["report"])
        a = c.execute(
            "SELECT a.id,a.display_name,a.version FROM library_legacy_bridge b JOIN library_audio a ON a.id=b.asset WHERE b.owner=? AND b.sample=? AND a.owner=? ORDER BY a.created LIMIT 1",
            (uid, sample, uid),
        ).fetchone()
        assets.append(
            {
                "sample_id": sample,
                "title": rep.get("title", "Actual profile recording"),
                "sample_sha": r["digest"],
                "library_asset": dict(a) if a else None,
            }
        )
    return {
        "id": pid,
        "name": doc.get("name", "Voice reference profile"),
        "items": assets,
        "scope": "Select a concrete saved recording. A profile average is not a playable recording.",
    }


def resolve_profile(db, settings, uid, pid, body):
    with db.connect() as c:
        profile = profile_samples(c, uid, pid)
        a = next(
            (x for x in profile["items"] if x["sample_id"] == body.sample_id), None
        )
        if not a:
            fail(404, "Recording not found in this profile.")
        if a["library_asset"]:
            row = store.owned(c, uid, a["library_asset"]["id"])
            store.verify_version(c, row)
            if profile.get("source")=="library_reference":
                if row["id"]!=a["sample_id"] or row["checksum"]!=a["sample_sha"]:
                    fail(409,"Reference profile recording checksum mismatch.")
                return store.view(c,row,True)
            # Mapping is accepted only for the exact recorded profile sample
            # bytes; not merely a coincidental bridge row.
            original_sample = c.execute(
                "SELECT digest,wav FROM audio WHERE id=? AND owner=?",
                (body.sample_id, uid),
            ).fetchone()
            if (
                not original_sample
                or digest(bytes(original_sample["wav"])) != a["sample_sha"]
                or a["sample_sha"] not in (row["analysis_checksum"], row["checksum"])
            ):
                fail(
                    409,
                    "Profile source integrity no longer matches the saved audio library asset.",
                )
            return store.view(c, row, True)
    return import_recording(
        db, settings, uid, body.workspace_id, "legacy", body.sample_id
    )


def assert_profile_asset(c, uid, pid, row):
    prof = profile_samples(c, uid, pid)
    if prof.get("source")=="library_reference":
        matching=next((a for a in prof["items"] if a["sample_id"]==row["id"] and a["sample_sha"]==row["checksum"]),None)
        if not matching:
            fail(422,"Selected recording is not a currently authorized reference profile asset.")
        return {"id":pid,"sample_id":row["id"],"sample_sha":row["checksum"],"name":prof["name"],"source":"library_reference"}
    sample = c.execute(
        "SELECT sample FROM library_legacy_bridge WHERE owner=? AND asset=?",
        (uid, row["id"]),
    ).fetchone()
    if not sample:
        fail(422, "Profile input must reference an actual profile recording.")
    src = next((a for a in prof["items"] if a["sample_id"] == sample["sample"]), None)
    if not src:
        fail(422, "Selected recording does not belong to this profile.")
    original = c.execute(
        "SELECT digest,wav FROM audio WHERE owner=? AND id=?", (uid, sample["sample"])
    ).fetchone()
    if (
        not original
        or digest(bytes(original["wav"])) != src["sample_sha"]
        or src["sample_sha"] not in (row["analysis_checksum"], row["checksum"])
    ):
        fail(409, "Profile recording checksum mismatch.")
    return {
        "id": pid,
        "sample_id": sample["sample"],
        "sample_sha": src["sample_sha"],
        "name": prof["name"],
    }


def exact_transcript(c, uid, row, tid, version):
    if not tid:
        return None
    doc, req = verified_source(c, uid, tid)
    if req["source_asset"] != row["id"] or req["source_sha"] != row["checksum"]:
        fail(422, "Transcript does not belong to this exact recording.")
    rec = transcript_revision(c, doc, version)
    if rec["kind"] not in ("provider_original", "human_corrected"):
        fail(
            422,
            "Select an original or human-corrected transcript, not a translation or subtitle rendition.",
        )
    return {
        "id": tid,
        "revision_id": rec["id"],
        "version": rec["version"],
        "checksum": rec["checksum"],
        "kind": rec["kind"],
        "language": rec["language"],
        "text": rec["text"],
        "duration_ms": req["duration_ms"],
        "words": rec["words"],
    }


def analysis_pin(a, row):
    if (
        a.get("asset_id") != row["id"]
        or a.get("asset_checksum") != row["checksum"]
        or not a.get("id")
        or not a.get("algorithm_version")
        or not isinstance(a.get("summary"), dict)
    ):
        fail(409, "Analysis does not match the selected exact recording.")
    return {
        "id": a["id"],
        "algorithm_version": a["algorithm_version"],
        "payload_checksum": a.get("payload_checksum"),
        "summary": a["summary"],
    }


def snapshot(db, settings, uid, body):
    # No write transaction is held while Task09 reads bytes, computes, or
    # persists analysis. Check audio/transcript pins again before committing.
    from ..voice_anatomy.service import analyze_asset

    with db.connect() as c:
        if (
            c.execute(
                "SELECT count(*) FROM comparison_lab_reports WHERE owner=?", (uid,)
            ).fetchone()[0]
            >= MAX_REPORTS
        ):
            fail(409, "Comparison report history limit reached.")
        inputs = []
        for item in body.inputs:
            r = store.owned(c, uid, item.asset_id)
            store.verify_version(c, r)
            tr = exact_transcript(
                c, uid, r, item.transcript_id, item.transcript_version
            )
            profile = (
                assert_profile_asset(c, uid, item.profile_id, r)
                if item.profile_id
                else None
            )
            inputs.append((r, tr, profile))
        if len({r["checksum"] for r, _, _ in inputs}) != len(inputs):
            fail(
                422,
                "Identical original recording bytes cannot be treated as independent comparison inputs.",
            )

    result_inputs = []
    for i, (row, tr, profile) in enumerate(inputs):
        a = analyze_asset(
            db,
            settings,
            uid,
            row["id"],
            transcript_id=tr["id"] if tr else None,
            transcript_version=tr["version"] if tr else None,
        )
        pin = analysis_pin(a, row)
        summary = dict(pin["summary"])
        # Exact metadata rather than fabricated acoustic measurements.
        summary.update(
            duration_ms=row["duration_ms"],
            sample_rate=row["sample_rate"],
            channels=row["channels"],
        )
        if isinstance(a.get("energy"), list):
            levels = sorted(
                v["rms_dbfs"]
                for v in a["energy"]
                if isinstance(v, dict) and finite(v.get("rms_dbfs"))
            )
            if levels:
                for fraction, label in ((0.5, "median"), (0.1, "p10"), (0.9, "p90")):
                    summary["energy_" + label + "_dbfs"] = round(
                        levels[round(fraction * (len(levels) - 1))], 3
                    )
        for prefix in ("pause", "breath_candidate"):
            if summary.get(prefix + "_count") and isinstance(
                summary.get(prefix + "_duration_ms"), (float, int)
            ):
                summary["mean_" + prefix + "_duration_ms"] = round(
                    summary[prefix + "_duration_ms"] / summary[prefix + "_count"], 3
                )
        result_inputs.append(
            {
                "ordinal": i,
                "asset_id": row["id"],
                "workspace_id": row["workspace"],
                "asset_checksum": row["checksum"],
                "analysis_audio_checksum": row["analysis_checksum"],
                "display_name": row["display_name"],
                "source_type": row["source_type"],
                "declared_source": row["declared_source"],
                "audio_version": row["version"],
                "profile": profile,
                "analysis_id": pin["id"],
                "algorithm_version": pin["algorithm_version"],
                "analysis_checksum": digest(dumps(pin)),
                "summary": summary,
                "transcript": tr,
            }
        )

    pairs = []
    for i in range(len(result_inputs)):
        for j in range(i + 1, len(result_inputs)):
            left, right = result_inputs[i], result_inputs[j]
            comparable = left["algorithm_version"] == right["algorithm_version"]
            pairs.append(
                {
                    "a": left["asset_id"],
                    "b": right["asset_id"],
                    "acoustic": deltas(left["summary"], right["summary"])
                    if comparable
                    else {},
                    "spectral_bands": band_deltas(left["summary"], right["summary"])
                    if comparable
                    else {},
                    "transcript": compare_transcripts(
                        left["transcript"],
                        right["transcript"],
                        same_text_confirmed=body.same_text_confirmed
                        and body.mode != "language_editions",
                    ),
                }
            )
    payload = {
        "title": body.title,
        "mode": body.mode,
        "notes": body.notes,
        "same_text_confirmed": body.same_text_confirmed,
        "algorithm_version": ALGORITHM,
        "inputs": result_inputs,
        "pairs": pairs,
        "scope": "Descriptive signal and transcript comparisons. Subjective listening reviews are separate; no universal similarity, naturalness, identity or truth score. No cross-language one-to-one timing alignment.",
    }
    if len(dumps(payload).encode()) > MAX_PAYLOAD:
        fail(
            413,
            "Comparison evidence is too large; select fewer recordings or bounded transcript regions.",
        )
    cid = ident()
    with db.connect(write=True) as c:
        if (
            c.execute(
                "SELECT count(*) FROM comparison_lab_reports WHERE owner=?", (uid,)
            ).fetchone()[0]
            >= MAX_REPORTS
        ):
            fail(409, "Comparison report history limit reached.")
        for pinned in result_inputs:
            row = store.owned(c, uid, pinned["asset_id"], pinned["workspace_id"])
            store.verify_version(c, row)
            if (
                row["checksum"] != pinned["asset_checksum"]
                or row["analysis_checksum"] != pinned["analysis_audio_checksum"]
            ):
                fail(409, "Recording changed before report commit.")
            tr = pinned["transcript"]
            if (
                tr
                and exact_transcript(c, uid, row, tr["id"], tr["version"])["checksum"]
                != tr["checksum"]
            ):
                fail(409, "Transcript changed before report commit.")
        c.execute(
            "INSERT INTO comparison_lab_reports VALUES(?,?,?,?,?,?)",
            (cid, uid, body.mode, dumps(payload), digest(dumps(payload)), now()),
        )
        for p in result_inputs:
            c.execute(
                "INSERT INTO comparison_lab_inputs VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    cid,
                    uid,
                    p["workspace_id"],
                    p["ordinal"],
                    p["asset_id"],
                    p["analysis_id"],
                    p["asset_checksum"],
                    p["analysis_checksum"],
                    p["transcript"]["revision_id"] if p["transcript"] else None,
                ),
            )
    return detail(db, uid, cid)


def base_report(c, uid, cid):
    r = c.execute(
        "SELECT * FROM comparison_lab_reports WHERE id=? AND owner=?", (cid, uid)
    ).fetchone()
    if not r:
        fail(404, "Comparison report not found.")
    p = json.loads(r["payload"])
    if digest(dumps(p)) != r["payload_sha"]:
        fail(409, "Stored comparison report integrity mismatch.")
    refs = c.execute(
        "SELECT * FROM comparison_lab_inputs WHERE comparison=? AND owner=? ORDER BY ordinal",
        (cid, uid),
    ).fetchall()
    if len(refs) != len(p["inputs"]):
        fail(409, "Comparison input manifest changed.")
    for ref, expected in zip(refs, p["inputs"]):
        if (
            ref["ordinal"],
            ref["asset"],
            ref["workspace"],
            ref["asset_sha"],
            ref["analysis_id"],
            ref["analysis_sha"],
            ref["transcript_version"],
        ) != (
            expected["ordinal"],
            expected["asset_id"],
            expected["workspace_id"],
            expected["asset_checksum"],
            expected["analysis_id"],
            expected["analysis_checksum"],
            expected["transcript"]["revision_id"] if expected["transcript"] else None,
        ):
            fail(409, "Comparison input manifest changed.")
        row = store.owned(c, uid, ref["asset"], ref["workspace"])
        store.verify_version(c, row)
        if (
            row["checksum"] != ref["asset_sha"]
            or row["analysis_checksum"] != expected["analysis_audio_checksum"]
        ):
            fail(409, "Comparison recording integrity mismatch.")
        tr = expected["transcript"]
        if tr:
            actual = exact_transcript(c, uid, row, tr["id"], tr["version"])
            if (
                actual["checksum"] != tr["checksum"]
                or actual["revision_id"] != tr["revision_id"]
            ):
                fail(409, "Comparison transcript integrity mismatch.")
    return r, p


def checked_events(c, uid, cid, max_revision=None):
    result = []
    for r in c.execute(
        "SELECT * FROM comparison_lab_events WHERE comparison=? AND owner=? ORDER BY ordinal",
        (cid, uid),
    ):
        p = json.loads(r["payload"])
        if r["ordinal"] != len(result) + 1 or digest(dumps(p)) != r["checksum"]:
            fail(409, "Comparison observation history integrity mismatch.")
        result.append(
            {
                "id": r["id"],
                "kind": r["kind"],
                "ordinal": r["ordinal"],
                "reviewer": r["reviewer"],
                "created": r["created"],
                "checksum": r["checksum"],
                "payload": p,
            }
        )
    if max_revision is not None and not 0 <= max_revision <= len(result):
        fail(404, "Comparison report revision not found.")
    return result if max_revision is None else result[:max_revision]


def detail(db, uid, cid, revision=None):
    from ..voice_anatomy.service import get_analysis

    with db.connect() as c:
        r, p = base_report(c, uid, cid)
        events = checked_events(c, uid, cid, revision)
        from .blind import owner_history
        blind_sessions = owner_history(c,uid,cid,(r,p)) if revision is None else []
        previews = []
        for preview in c.execute(
            "SELECT id,ordinal,metadata,metadata_sha,size,checksum FROM comparison_lab_previews WHERE comparison=? AND owner=? ORDER BY ordinal",
            (cid, uid),
        ):
            meta = json.loads(preview["metadata"])
            if digest(dumps(meta)) != preview["metadata_sha"]:
                fail(409, "Processed audition metadata integrity mismatch.")
            previews.append(
                {
                    **meta,
                    "id": preview["id"],
                    "size": preview["size"],
                    "checksum": preview["checksum"],
                }
            )
    for expected in p["inputs"]:
        actual = get_analysis(db, uid, expected["analysis_id"])
        pin = analysis_pin(
            actual, {"id": expected["asset_id"], "checksum": expected["asset_checksum"]}
        )
        if digest(dumps(pin)) != expected["analysis_checksum"]:
            fail(409, "Comparison analysis snapshot integrity mismatch.")
    return {
        "id": cid,
        "created": r["created"],
        "report_revision": len(events),
        "report_checksum": r["payload_sha"],
        **p,
        "annotations": [x for x in events if x["kind"] == "annotation"],
        "reviews": [x for x in events if x["kind"] == "review"],
        "history": [
            {k: x[k] for k in ("id", "kind", "ordinal", "created", "checksum")}
            for x in events
        ],
        "processed_auditions": previews,
        "blind_listening_sessions": blind_sessions,
    }


def observe(db, uid, cid, kind, body):
    # Check pinned analysis before a new append-only event.
    detail(db, uid, cid)
    with db.connect(write=True) as c:
        _, p = base_report(c, uid, cid)
        events = checked_events(c, uid, cid)
        if len(events) >= MAX_EVENTS:
            fail(409, "Comparison observation limit reached.")
        selected = {x["asset_id"]: x for x in p["inputs"]}
        if kind == "annotation":
            item = selected.get(body.asset_id)
            if (
                not item
                or not 0
                <= body.start_ms
                < body.end_ms
                <= item["summary"]["duration_ms"]
            ):
                fail(422, "Annotation region is outside this comparison's recording.")
        else:
            if (
                len(set(body.asset_ids)) != len(selected)
                or set(body.asset_ids) != set(selected)
                or set(body.ratings) != set(selected)
            ):
                fail(
                    422,
                    "Rate and explicitly listen to each exact recording in this report.",
                )
            if (
                body.preferred_asset_id is not None
                and body.preferred_asset_id not in selected
            ):
                fail(422, "Preferred recording must be in this comparison.")
        value = body.model_dump(mode="json")
        if kind == "review":
            value["scope"] = (
                "Self-reported subjective listening observations by the signed-in reviewer. Not an independently controlled blinded experiment or objective score."
            )
            value["input_checksums"] = {
                aid: item["asset_checksum"] for aid, item in selected.items()
            }
        c.execute(
            "INSERT INTO comparison_lab_events VALUES(?,?,?,?,?,?,?,?,?)",
            (
                ident(),
                cid,
                uid,
                len(events) + 1,
                kind,
                dumps(value),
                digest(dumps(value)),
                uid,
                now(),
            ),
        )
    return detail(db, uid, cid)
