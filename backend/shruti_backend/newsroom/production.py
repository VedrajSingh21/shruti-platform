"""Narration references, transcript screening, human review and immutable release packs."""

from __future__ import annotations

import io
import json
import wave

from fastapi import HTTPException

from ..db import digest, dumps, ident, now
from .service import (
    access,
    active_variant,
    audit_checksum,
    current_source_for_variant,
    event,
    fail,
    get_source,
    get_variant,
    is_archived,
    latest_asset,
    script_approval,
    segment_digest,
    variant_heads,
    variant_view,
)
from .verification import transcript_screen


def get_asset(c, sid, aid):
    row = c.execute(
        "SELECT * FROM news_assets WHERE story=? AND id=?", (sid, aid)
    ).fetchone()
    if row is None:
        fail(404, "Narration asset not found.")
    return row


def asset_bytes(c, asset):
    row = c.execute(
        "SELECT wav,digest,report FROM audio WHERE id=? AND owner=?",
        (asset["sample"], asset["producer"]),
    ).fetchone()
    if (
        not row
        or digest(bytes(row["wav"])) != row["digest"]
        or row["digest"] != asset["audio_digest"]
    ):
        fail(
            409,
            "Narration audio is missing or its bytes no longer match the recorded digest.",
        )
    report = json.loads(row["report"])
    if (
        not report.get("rightsAttested")
        or report.get("checksumSha256") != row["digest"]
    ):
        fail(409, "Narration rights or stored audio metadata are not verified.")
    return bytes(row["wav"]), report


def latest_screen(c, aid):
    return c.execute(
        "SELECT * FROM news_screens WHERE asset=? ORDER BY sequence DESC LIMIT 1",
        (aid,),
    ).fetchone()


def latest_review(c, aid):
    return c.execute(
        "SELECT * FROM news_audio_reviews WHERE asset=? ORDER BY sequence DESC LIMIT 1",
        (aid,),
    ).fetchone()


def screen_view(r):
    return {**dict(r), "result": json.loads(r["result"])} if r else None


def review_view(r):
    return {**dict(r), "claims": json.loads(r["claims"])} if r else None


def generation_view(c, sid, gid):
    row = c.execute(
        "SELECT * FROM news_generation_drafts WHERE story=? AND id=?", (sid, gid)
    ).fetchone()
    if not row:
        fail(404, "Narration generation draft not found.")
    payload = json.loads(row["payload"])
    if audit_checksum(payload) != row["checksum"]:
        fail(409, "Narration generation draft checksum mismatch.")
    return {
        "id": row["id"],
        "variant_id": row["variant"],
        "payload": payload,
        "checksum": row["checksum"],
        "actor": row["actor"],
        "created": row["created"],
        "status": "draft_only",
        "provider_calls": 0,
        "scope": "Requested narration settings, not proof of generation, billing or actual provider configuration.",
    }


def generation_draft(c, uid, sid, vid, body):
    story, _ = access(c, uid, sid, {"owner", "editor"})
    variant = get_variant(c, sid, vid)
    source, _ = current_source_for_variant(c, story, variant)
    if not script_approval(c, variant) or body.script_checksum != variant["checksum"]:
        fail(
            409, "Generation draft requires the exact current approved language script."
        )
    script = json.loads(variant["payload"])
    payload = {
        "source_version": source["version"],
        "source_sha256": source["checksum"],
        "source_segment_digest": variant["source_segment_digest"],
        "script_checksum": variant["checksum"],
        "text": script["text"],
        "language": variant["language"],
        "requested_delivery": script["requested_delivery"],
    }
    checksum = audit_checksum(payload)
    prior = c.execute(
        "SELECT id FROM news_generation_drafts WHERE variant=? AND checksum=?",
        (vid, checksum),
    ).fetchone()
    if prior:
        return generation_view(c, sid, prior["id"])
    gid = ident()
    c.execute(
        "INSERT INTO news_generation_drafts VALUES(?,?,?,?,?,?,?)",
        (gid, sid, vid, dumps(payload), checksum, uid, now()),
    )
    event(
        c,
        sid,
        uid,
        "narration_draft_created",
        gid,
        {
            "script_checksum": variant["checksum"],
            "checksum": checksum,
            "provider_calls": 0,
        },
    )
    return generation_view(c, sid, gid)


def modification_provenance(c, producer, sample):
    """Detect a library derivative without exposing unrelated private assets."""
    rows = c.execute(
        """SELECT l.checksum,l.source_ref,o.algorithm,o.checksum AS operation_checksum
           FROM library_legacy_bridge b JOIN library_audio l ON l.id=b.asset AND l.owner=b.owner
           LEFT JOIN audio_refinement_outputs x ON x.asset=l.id
           LEFT JOIN audio_refinement_operations o ON o.id=x.operation_id AND o.owner=l.owner
           WHERE b.owner=? AND b.sample=? AND l.source_type='processed' ORDER BY l.id""",
        (producer, sample),
    ).fetchall()
    if not rows:
        return None
    return {
        "disclosure": "Processed audio derivative; not the original source recording.",
        "versions": [
            {
                "sha256": row["checksum"],
                "edit_algorithm": row["algorithm"],
                "edit_operation_sha256": row["operation_checksum"],
            }
            for row in rows
        ],
    }


def asset_view(c, asset):
    # Private story access already checked. Do not expose producer's other audio.
    return {
        "id": asset["id"],
        "variant_id": asset["variant"],
        "sequence": asset["sequence"],
        "sha256": asset["audio_digest"],
        "source_kind": asset["source_kind"],
        "producer": asset["producer"],
        "created": asset["created"],
        "generation_draft": generation_view(
            c, asset["story"], asset["generation_draft"]
        )
        if asset["generation_draft"]
        else None,
        "provenance": "manually_attached_recording",
        "modification_provenance": modification_provenance(
            c, asset["producer"], asset["sample"]
        ),
        "screen": screen_view(latest_screen(c, asset["id"])),
        "review": review_view(latest_review(c, asset["id"])),
    }


def asset_is_current(c, story, asset):
    variant = get_variant(c, story["id"], asset["variant"])
    current_source_for_variant(c, story, variant)
    if not script_approval(c, variant):
        fail(409, "The exact language script is not approved.")
    current = latest_asset(c, variant["id"])
    if not current or current["id"] != asset["id"]:
        fail(409, "A newer narration asset supersedes this recording.")
    return variant


def attach_audio(c, uid, sid, vid, body):
    story, _ = access(c, uid, sid, {"owner", "editor"})
    variant = get_variant(c, sid, vid)
    current_source_for_variant(c, story, variant)
    if variant["checksum"] != body.script_checksum or not script_approval(c, variant):
        fail(
            409, "Approve the exact current script before attaching an audio recording."
        )
    if body.generation_draft_id:
        generation = generation_view(c, sid, body.generation_draft_id)
        if (
            generation["variant_id"] != vid
            or generation["payload"]["script_checksum"] != variant["checksum"]
            or body.source_kind != "synthetic_narration"
        ):
            fail(
                409,
                "Generation draft belongs to a different script or requires synthetic narration.",
            )
    count = c.execute(
        "SELECT count(*) FROM news_assets WHERE story=?", (sid,)
    ).fetchone()[0]
    if count >= 500:
        fail(409, "Story narration asset limit reached.")
    row = c.execute(
        "SELECT digest,report,wav FROM audio WHERE owner=? AND id=?",
        (uid, body.sample_id),
    ).fetchone()
    if not row:
        fail(404, "Owned recording not found.")
    report = json.loads(row["report"])
    if (
        not report.get("rightsAttested")
        or report.get("checksumSha256") != row["digest"]
        or digest(bytes(row["wav"])) != row["digest"]
    ):
        fail(409, "Recording rights or byte integrity could not be verified.")
    if (
        report.get("sourceType") == "human_reference"
        and body.source_kind == "synthetic_narration"
    ):
        fail(422, "Human-reference audio cannot be relabeled as synthetic narration.")
    if (
        report.get("sourceType") == "ai_generated"
        and body.source_kind == "human_narration"
    ):
        fail(422, "AI-generated audio requires synthetic narration disclosure.")
    if (
        modification_provenance(c, uid, body.sample_id)
        and not body.confirms_modification_disclosure
    ):
        fail(
            422,
            "Confirm the processed recording and disclose its modifications before attachment.",
        )
    prior = latest_asset(c, vid)
    if (
        prior
        and prior["sample"] == body.sample_id
        and prior["audio_digest"] == row["digest"]
        and prior["source_kind"] == body.source_kind
        and prior["generation_draft"] == body.generation_draft_id
    ):
        return asset_view(c, prior)
    retained = c.execute(
        "SELECT coalesce(sum(length(a.wav)),0) FROM news_assets n JOIN audio a ON a.id=n.sample WHERE n.story=?",
        (sid,),
    ).fetchone()[0]
    if retained + len(row["wav"]) > 256 * 1024 * 1024:
        fail(409, "Story narration byte budget exhausted.")
    sequence = prior["sequence"] + 1 if prior else 1
    if sequence > 10:
        fail(409, "Narration version limit reached for this script.")
    aid = ident()
    c.execute(
        "INSERT INTO news_assets VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            aid,
            sid,
            vid,
            body.sample_id,
            row["digest"],
            sequence,
            body.source_kind,
            uid,
            now(),
            body.generation_draft_id,
        ),
    )
    event(
        c,
        sid,
        uid,
        "audio_attached",
        aid,
        {
            "script_id": vid,
            "audio_digest": row["digest"],
            "source_kind": body.source_kind,
        },
    )
    return asset_view(c, get_asset(c, sid, aid))


def record_served(c, uid, sid, aid):
    access(c, uid, sid)
    asset = get_asset(c, sid, aid)
    audio, _ = asset_bytes(c, asset)
    c.execute(
        "INSERT INTO news_served VALUES(?,?,?,?) ON CONFLICT(asset,listener) DO UPDATE SET digest=excluded.digest,served=excluded.served",
        (aid, uid, asset["audio_digest"], now()),
    )
    return audio, asset["audio_digest"]


def create_screen(c, uid, sid, aid, body):
    story, _ = access(c, uid, sid, {"owner", "editor", "reviewer"})
    asset = get_asset(c, sid, aid)
    variant = asset_is_current(c, story, asset)
    if body.audio_digest != asset["audio_digest"]:
        fail(409, "Screen is not bound to the current narration digest.")
    asset_bytes(c, asset)
    prior = latest_screen(c, aid)
    if (
        prior
        and prior["transcript"] == body.transcript
        and prior["provenance"] == body.provenance
    ):
        return screen_view(prior)
    sequence = prior["sequence"] + 1 if prior else 1
    if sequence > 20:
        fail(409, "Transcript screen history limit reached.")
    result = transcript_screen(json.loads(variant["payload"]), body.transcript)
    scid = ident()
    c.execute(
        "INSERT INTO news_screens VALUES(?,?,?,?,?,?,?,?)",
        (
            scid,
            aid,
            sequence,
            body.transcript,
            body.provenance,
            dumps(result),
            uid,
            now(),
        ),
    )
    event(
        c,
        sid,
        uid,
        "transcript_screened",
        scid,
        {"asset": aid, "status": result["status"], "provenance": body.provenance},
    )
    return screen_view(latest_screen(c, aid))


def review_audio(c, uid, sid, aid, body):
    story, _ = access(c, uid, sid, {"owner", "editor", "reviewer"})
    asset = get_asset(c, sid, aid)
    variant = asset_is_current(c, story, asset)
    if (
        body.script_checksum != variant["checksum"]
        or body.audio_digest != asset["audio_digest"]
    ):
        fail(409, "Review does not match the exact script and audio.")
    asset_bytes(c, asset)
    served = c.execute(
        "SELECT digest FROM news_served WHERE asset=? AND listener=?", (aid, uid)
    ).fetchone()
    if not served or served["digest"] != asset["audio_digest"]:
        fail(
            409,
            "Open the actual narration audio before recording a listening judgment.",
        )
    screen = latest_screen(c, aid)
    if not screen or screen["id"] != body.screen_id:
        fail(409, "Review must reference the latest transcript screen.")
    required = set(json.loads(variant["payload"])["bindings"])
    if (
        len(body.confirmed_claim_keys) != len(set(body.confirmed_claim_keys))
        or not set(body.confirmed_claim_keys) <= required
    ):
        fail(
            422,
            "Confirmed claim keys must be distinct and belong to the approved script.",
        )
    if body.decision == "approved":
        if (
            set(body.confirmed_claim_keys) != required
            or not body.editorial_fidelity_confirmed
        ):
            fail(
                409,
                "Listen and confirm every source claim and overall editorial fidelity before approval.",
            )
        if (
            asset["source_kind"] == "synthetic_narration"
            or modification_provenance(c, asset["producer"], asset["sample"])
        ) and not body.disclosure_confirmed:
            fail(
                409,
                "Confirm AI narration or recording modification disclosure before approval.",
            )
        if (
            json.loads(screen["result"])["status"] == "suspected_discrepancy"
            and not body.note
        ):
            fail(
                409,
                "Explain how the actual listening review resolves the suspected transcript discrepancy.",
            )
    elif not body.note:
        fail(422, "Record the unresolved or correction issue in a review note.")
    previous = latest_review(c, aid)
    sequence = previous["sequence"] + 1 if previous else 1
    if sequence > 20:
        fail(409, "Audio review history limit reached.")
    rid = ident()
    claim_info = {
        "confirmed_keys": body.confirmed_claim_keys,
        "editorial_fidelity_confirmed": body.editorial_fidelity_confirmed,
        "distinct_from_producer": uid != asset["producer"],
        "proof": "Editor/listener attestation; serving bytes is not proof of hearing.",
    }
    c.execute(
        "INSERT INTO news_audio_reviews VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            rid,
            aid,
            body.screen_id,
            sequence,
            uid,
            body.decision,
            body.script_checksum,
            body.audio_digest,
            dumps(claim_info),
            body.note,
            int(body.disclosure_confirmed),
            now(),
        ),
    )
    event(
        c,
        sid,
        uid,
        "audio_reviewed",
        rid,
        {"asset": aid, "decision": body.decision, "screen": body.screen_id},
    )
    return review_view(latest_review(c, aid))


def editorial_status(c, story, source, segment, language, *, verify_bytes=False):
    v = active_variant(c, story["id"], segment["key"], language)
    result = {
        "segment_key": segment["key"],
        "language": language,
        "state": "needs_script",
        "variant_id": v["id"] if v else None,
        "asset_id": None,
    }
    if v is None:
        return result
    if v["source_segment_digest"] != segment_digest(source, segment):
        result["state"] = "stale_source"
        return result
    if not source["approved"]:
        result["state"] = "needs_source_approval"
        return result
    try:
        v = get_variant(c, story["id"], v["id"])
    except HTTPException:
        result["state"] = "evidence_integrity_problem"
        return result
    script_rev = script_approval(c, v)
    if not script_rev:
        result["state"] = "needs_script_review"
        return result
    asset = latest_asset(c, v["id"])
    if not asset:
        result["state"] = "needs_audio"
        return result
    result["asset_id"] = asset["id"]
    screen = latest_screen(c, asset["id"])
    if not screen:
        result["state"] = "needs_transcript"
        return result
    review = latest_review(c, asset["id"])
    if not review or review["screen"] != screen["id"]:
        result["state"] = "needs_audio_review"
        return result
    if review["decision"] != "approved":
        result["state"] = review["decision"]
        return result
    if (
        review["script_checksum"] != v["checksum"]
        or review["audio_digest"] != asset["audio_digest"]
        or (
            (
                asset["source_kind"] == "synthetic_narration"
                or modification_provenance(c, asset["producer"], asset["sample"])
            )
            and not review["disclosure"]
        )
    ):
        result["state"] = "evidence_integrity_problem"
        return result
    if verify_bytes:
        try:
            asset_bytes(c, asset)
        except HTTPException:
            result["state"] = "evidence_integrity_problem"
            return result
    result.update(
        state="approved",
        script_checksum=v["checksum"],
        source_segment_digest=v["source_segment_digest"],
        pinned_source_version=v["source_version"],
        script=json.loads(v["payload"])["text"],
        bindings=json.loads(v["payload"])["bindings"],
        script_approval=script_rev,
        audio_sha256=asset["audio_digest"],
        source_kind=asset["source_kind"],
        requested_delivery=json.loads(v["payload"])["requested_delivery"],
        audio_producer=asset["producer"],
        audio_created=asset["created"],
        audio_provenance="manually_attached_recording",
        generation_draft=generation_view(c, story["id"], asset["generation_draft"])
        if asset["generation_draft"]
        else None,
        screen=screen_view(screen),
        review=review_view(review),
        byte_integrity="verified" if verify_bytes else "not_checked",
    )
    provenance = modification_provenance(c, asset["producer"], asset["sample"])
    if provenance is not None:
        result["modification_provenance"] = provenance
    return result


def current_status(c, story, *, verify_bytes=False):
    source = get_source(c, story["id"], story["current_version"])
    langs = json.loads(story["target_languages"])
    items = [
        editorial_status(c, story, source, seg, lang, verify_bytes=verify_bytes)
        for lang in langs
        for seg in source["payload"]["segments"]
    ]
    return source, items


def corrections(c, story):
    source, states = current_status(c, story)
    state = {(r["segment_key"], r["language"]): r["state"] for r in states}
    result = []
    for r in c.execute(
        "SELECT * FROM news_corrections WHERE story=? ORDER BY to_version DESC,segment_key",
        (story["id"],),
    ):
        payload = json.loads(r["payload"])
        current = {
            lang: state.get((r["segment_key"], lang), "removed_from_current_source")
            for lang in json.loads(story["target_languages"])
        }
        result.append(
            {
                "id": r["id"],
                "from_version": r["from_version"],
                "to_version": r["to_version"],
                "segment_key": r["segment_key"],
                "change_kind": r["change_kind"],
                "created": r["created"],
                **payload,
                "current_language_states": current,
                "is_latest_revision": r["to_version"] == source["version"],
            }
        )
    return result


def independent_segment_review(c, story, track):
    review = track.get("review") or {}
    uid = review.get("reviewer")
    if not uid or uid in (story["owner"], track.get("audio_producer")):
        return False
    return bool(c.execute(
        "SELECT 1 FROM news_members WHERE story=? AND user_id=? AND role='reviewer'",
        (story["id"], uid),
    ).fetchone())


def prepare_release(c, story):
    source, items = current_status(c, story, verify_bytes=True)
    blockers = [
        {
            "segment_key": r["segment_key"],
            "language": r["language"],
            "state": r["state"] if r["state"] != "approved" else "needs_independent_review",
        }
        for r in items
        if r["state"] != "approved" or not independent_segment_review(c, story, r)
    ]
    if not source["approved"]:
        blockers.insert(0, {"state": "needs_source_approval"})
    manifest = None
    if not blockers:
        manifest = {
            "format": "shruti-private-editorial-release-v1",
            "story_id": story["id"],
            "source_version": source["version"],
            "source_sha256": source["checksum"],
            "source": source["payload"],
            "source_approval": source["approval"],
            "languages": json.loads(story["target_languages"]),
            "segments": items,
            "synthetic_audio_present": any(
                x["source_kind"] == "synthetic_narration" for x in items
            ),
            "scope": "Approved source fidelity and recorded editorial attestations only. This is not a determination of real-world truth or proof of external publication.",
        }
    return {
        "ready": not blockers,
        "blockers": blockers,
        "approval_checksum": audit_checksum(manifest) if manifest else None,
        "manifest": manifest,
    }


def create_release(c, uid, sid, body):
    story, _ = access(c, uid, sid, {"owner", "editor"})
    plan = prepare_release(c, story)
    if not plan["ready"] or plan["approval_checksum"] != body.approval_checksum:
        fail(
            409,
            "Release is not ready or exact approval checksum changed; review the current package.",
        )
    existing = c.execute(
        "SELECT * FROM news_releases WHERE story=? AND checksum=?",
        (sid, body.approval_checksum),
    ).fetchone()
    if existing:
        return release_view(c, story, existing, plan)
    if (
        c.execute(
            "SELECT count(*) FROM news_releases WHERE story=?", (sid,)
        ).fetchone()[0]
        >= 100
    ):
        fail(409, "Private release history limit reached.")
    rid = ident()
    c.execute(
        "INSERT INTO news_releases VALUES(?,?,?,?,?,?,?)",
        (
            rid,
            sid,
            story["current_version"],
            dumps(plan["manifest"]),
            body.approval_checksum,
            uid,
            now(),
        ),
    )
    event(
        c,
        sid,
        uid,
        "release_created",
        rid,
        {
            "source_version": story["current_version"],
            "checksum": body.approval_checksum,
        },
    )
    return release_view(c, story, get_release(c, sid, rid), plan)


def get_release(c, sid, rid):
    r = c.execute(
        "SELECT * FROM news_releases WHERE id=? AND story=?", (rid, sid)
    ).fetchone()
    if not r:
        fail(404, "Private release not found.")
    if audit_checksum(json.loads(r["manifest"])) != r["checksum"]:
        fail(409, "Stored release manifest checksum mismatch.")
    return r


def release_view(c, story, r, plan=None):
    if plan is None:
        plan = prepare_release(c, story)
    stale = not plan["ready"] or plan["approval_checksum"] != r["checksum"]
    affected = [
        {
            "id": x["id"],
            "to_version": x["to_version"],
            "segment_key": x["segment_key"],
            "change_kind": x["change_kind"],
        }
        for x in c.execute(
            "SELECT id,to_version,segment_key,change_kind FROM news_corrections WHERE story=? AND to_version>? ORDER BY to_version,segment_key",
            (story["id"], r["source_version"]),
        )
    ]
    return {
        "id": r["id"],
        "story_id": r["story"],
        "source_version": r["source_version"],
        "manifest": json.loads(r["manifest"]),
        "manifest_sha256": r["checksum"],
        "created": r["created"],
        "actor": r["actor"],
        "stale": stale,
        "current_source_version": story["current_version"],
        "correction_notice": affected,
        "scope": "Private release artifact. A stale release is historical; previously exported or externally published audio cannot be recalled automatically.",
    }


def story_detail(c, uid, sid):
    story, role = access(c, uid, sid)
    source, states = current_status(c, story)
    variants = [variant_view(c, story, v) for v in variant_heads(c, sid)]
    releases = [
        {
            "id": r["id"],
            "source_version": r["source_version"],
            "checksum": r["checksum"],
            "created": r["created"],
            "source_outdated": r["source_version"] != source["version"],
        }
        for r in c.execute(
            "SELECT id,source_version,checksum,created FROM news_releases WHERE story=? ORDER BY created DESC,id",
            (sid,),
        )
    ]
    return {
        "id": sid,
        "role": role,
        "archived": is_archived(c, sid),
        "source": source,
        "target_languages": json.loads(story["target_languages"]),
        "variants": variants,
        "language_status": states,
        "releases": releases,
        "scope": "Dashboard states are metadata-only; prepare/export verifies exact current audio bytes.",
    }


def release_audio(c, story, r, language):
    view = release_view(c, story, r)
    if view["stale"]:
        fail(
            409,
            "Release is stale; prepare and approve a current correction before exporting narration.",
        )
    tracks = [s for s in view["manifest"]["segments"] if s["language"] == language]
    if not tracks:
        fail(404, "Language not in release.")
    result = io.BytesIO()
    expected = None
    size = 0
    with wave.open(result, "wb") as out:
        for segment in tracks:
            asset = get_asset(c, story["id"], segment["asset_id"])
            raw, _ = asset_bytes(c, asset)
            with wave.open(io.BytesIO(raw), "rb") as w:
                params = (
                    w.getnchannels(),
                    w.getsampwidth(),
                    w.getframerate(),
                    w.getcomptype(),
                )
                if expected is None:
                    expected = params
                    out.setnchannels(params[0])
                    out.setsampwidth(params[1])
                    out.setframerate(params[2])
                elif expected != params:
                    fail(
                        409,
                        "Segments have incompatible PCM settings; export individual approved segments.",
                    )
                frames = w.readframes(w.getnframes())
                size += len(frames)
                if size > 64 * 1024 * 1024:
                    fail(
                        409,
                        "Language export exceeds the local bundle limit; use individual segments.",
                    )
                out.writeframesraw(frames)
    return result.getvalue()
