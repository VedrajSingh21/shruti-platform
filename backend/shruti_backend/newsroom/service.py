"""Transactional source, script, correction and collaboration state.

Every lookup is tied to an authorized story. Source and script versions are
append-only; approval never follows changed content implicitly.
"""

from __future__ import annotations

import json
import secrets
import time

from fastapi import HTTPException

from ..db import digest, dumps, ident, now
from .verification import script_screen, source_payload

STORY_LIMIT = 50
SOURCE_LIMIT = 50
SCRIPT_LIMIT = 20


def fail(status, message):
    raise HTTPException(status, message)


def is_archived(c, sid):
    return bool(
        c.execute(
            "SELECT 1 FROM news_ingestion_archive WHERE story=?", (sid,)
        ).fetchone()
    )


def access(c, uid, sid, roles=None, *, mutable=True):
    row = c.execute("SELECT * FROM news_stories WHERE id=?", (sid,)).fetchone()
    if not row:
        fail(404, "Story not found.")
    role = "owner" if row["owner"] == uid else None
    if role is None:
        member = c.execute(
            "SELECT role FROM news_members WHERE story=? AND user_id=?", (sid, uid)
        ).fetchone()
        role = member["role"] if member else None
    if role is None:
        fail(404, "Story not found.")
    if roles and role not in roles:
        fail(403, "This editorial role cannot perform that action.")
    if roles and mutable and is_archived(c, sid):
        fail(409, "Story is archived; restore it before editing.")
    return row, role


def event(c, sid, actor, kind, object_id, detail=None):
    c.execute(
        "INSERT INTO news_events(story,actor,kind,object_id,detail,created) VALUES(?,?,?,?,?,?)",
        (sid, actor, kind, str(object_id), dumps(detail or {}), now()),
    )


def audit_checksum(payload):
    return digest(dumps(payload))


def get_source(c, sid, version):
    row = c.execute(
        "SELECT * FROM news_sources WHERE story=? AND version=?", (sid, version)
    ).fetchone()
    if row is None:
        fail(404, "Source version not found.")
    payload = json.loads(row["payload"])
    if audit_checksum(payload) != row["checksum"]:
        fail(409, "Stored source checksum does not match its content.")
    review = c.execute(
        "SELECT reviewer,checksum,created FROM news_source_reviews WHERE story=? AND version=?",
        (sid, version),
    ).fetchone()
    approved = bool(review and review["checksum"] == row["checksum"])
    return {
        "story_id": sid,
        "version": version,
        "checksum": row["checksum"],
        "payload": payload,
        "reason": row["reason"],
        "created": row["created"],
        "actor": row["actor"],
        "approval": dict(review) if review else None,
        "approved": approved,
    }


def segments(source):
    return {x["key"]: x for x in source["payload"]["segments"]}


def segment_digest(source, segment):
    # Headline/context changes conservatively invalidate every segment.
    p = source["payload"]
    return audit_checksum(
        {
            "title": p["title"],
            "source_language": p["source_language"],
            "context_epoch": p["context_epoch"],
            "segment": segment,
        }
    )


def story_summary(c, row, role):
    source = get_source(c, row["id"], row["current_version"])
    return {
        "id": row["id"],
        "title": source["payload"]["title"],
        "source_language": row["source_language"],
        "target_languages": json.loads(row["target_languages"]),
        "current_version": row["current_version"],
        "source_approved": source["approved"],
        "archived": is_archived(c, row["id"]),
        "role": role,
        "created": row["created"],
        "updated": row["updated"],
    }


def list_stories(c, uid, limit, offset):
    rows = c.execute(
        "SELECT s.*, CASE WHEN s.owner=? THEN 'owner' ELSE m.role END AS actor_role FROM news_stories s LEFT JOIN news_members m ON m.story=s.id AND m.user_id=? WHERE s.owner=? OR m.user_id=? ORDER BY s.updated DESC,s.id LIMIT ? OFFSET ?",
        (uid, uid, uid, uid, limit, offset),
    ).fetchall()
    total = c.execute(
        "SELECT count(*) FROM news_stories s WHERE s.owner=? OR EXISTS(SELECT 1 FROM news_members m WHERE m.story=s.id AND m.user_id=?)",
        (uid, uid),
    ).fetchone()[0]
    return {
        "items": [story_summary(c, r, r["actor_role"]) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def create_story(c, uid, body):
    if len(set(body.target_languages)) != len(body.target_languages):
        fail(422, "Target languages must be distinct.")
    if (
        c.execute("SELECT count(*) FROM news_stories WHERE owner=?", (uid,)).fetchone()[
            0
        ]
        >= STORY_LIMIT
    ):
        fail(409, "Story limit reached.")
    payload = source_payload(body.title, body.segments, body.source_language)
    payload["context_epoch"] = 1
    sid = ident()
    ts = now()
    c.execute(
        "INSERT INTO news_stories VALUES(?,?,?,?,?,?,?)",
        (sid, uid, body.source_language, dumps(body.target_languages), 1, ts, ts),
    )
    checksum = audit_checksum(payload)
    c.execute(
        "INSERT INTO news_sources VALUES(?,?,?,?,?,?,?)",
        (sid, 1, dumps(payload), checksum, "Initial authorized source", uid, ts),
    )
    event(c, sid, uid, "source_created", 1, {"checksum": checksum})
    return {
        **story_summary(c, access(c, uid, sid)[0], "owner"),
        "source": get_source(c, sid, 1),
    }


def variant_heads(c, sid):
    return c.execute(
        "SELECT v.* FROM news_variants v WHERE v.story=? AND v.version=(SELECT max(v2.version) FROM news_variants v2 WHERE v2.story=v.story AND v2.segment_key=v.segment_key AND v2.language=v.language) ORDER BY v.segment_key,v.language",
        (sid,),
    ).fetchall()


def active_variant(c, sid, key, language):
    return c.execute(
        "SELECT * FROM news_variants WHERE story=? AND segment_key=? AND language=? ORDER BY version DESC LIMIT 1",
        (sid, key, language),
    ).fetchone()


def latest_asset(c, vid):
    return c.execute(
        "SELECT * FROM news_assets WHERE variant=? ORDER BY sequence DESC LIMIT 1",
        (vid,),
    ).fetchone()


def change_source(c, uid, sid, body):
    story, _ = access(c, uid, sid, {"owner", "editor"})
    current = story["current_version"]
    if body.expected_version != current:
        fail(409, "Source changed; refresh before saving a correction.")
    if current >= SOURCE_LIMIT:
        fail(409, "Source revision limit reached.")
    old = get_source(c, sid, current)
    payload = source_payload(body.title, body.segments, story["source_language"])
    old_keys = [x["key"] for x in old["payload"]["segments"]]
    new_keys = [x["key"] for x in payload["segments"]]
    reordered = [k for k in old_keys if k in new_keys] != [
        k for k in new_keys if k in old_keys
    ]
    payload["context_epoch"] = old["payload"]["context_epoch"] + int(
        body.invalidate_all or reordered
    )
    checksum = audit_checksum(payload)
    if checksum == old["checksum"]:
        fail(409, "Source content is unchanged.")
    new_version = current + 1
    ts = now()
    c.execute(
        "INSERT INTO news_sources VALUES(?,?,?,?,?,?,?)",
        (sid, new_version, dumps(payload), checksum, body.reason, uid, ts),
    )
    new = get_source(c, sid, new_version)
    before, after = segments(old), segments(new)
    heads = variant_heads(c, sid)
    impact = []
    for key in sorted(set(before) | set(after)):
        previous, updated = before.get(key), after.get(key)
        old_digest = segment_digest(old, previous) if previous else None
        new_digest = segment_digest(new, updated) if updated else None
        if old_digest == new_digest:
            continue
        kind = (
            "added" if previous is None else "removed" if updated is None else "changed"
        )
        a = {x["key"]: x for x in (previous or {}).get("claims", [])}
        b = {x["key"]: x for x in (updated or {}).get("claims", [])}
        changed_claims = [
            {"key": k, "before": a.get(k), "after": b.get(k)}
            for k in sorted(set(a) | set(b))
            if {x: y for x, y in (a.get(k) or {}).items() if x != "source_span"}
            != {x: y for x, y in (b.get(k) or {}).items() if x != "source_span"}
        ]
        assets = []
        for v in heads:
            if v["segment_key"] != key:
                continue
            asset = latest_asset(c, v["id"])
            assets.append(
                {
                    "language": v["language"],
                    "variant_id": v["id"],
                    "audio_asset_id": asset["id"] if asset else None,
                }
            )
        detail = {
            "before_segment_digest": old_digest,
            "after_segment_digest": new_digest,
            "changed_claims": changed_claims,
            "affected_recordings": assets,
            "target_languages": json.loads(story["target_languages"]),
        }
        cid = ident()
        c.execute(
            "INSERT INTO news_corrections VALUES(?,?,?,?,?,?,?,?)",
            (cid, sid, current, new_version, key, kind, dumps(detail), ts),
        )
        impact.append({"id": cid, "segment_key": key, "change_kind": kind, **detail})
    c.execute(
        "UPDATE news_stories SET current_version=?,updated=? WHERE id=?",
        (new_version, ts, sid),
    )
    event(
        c,
        sid,
        uid,
        "source_revised",
        new_version,
        {
            "checksum": checksum,
            "affected_segments": [x["segment_key"] for x in impact],
            "invalidate_all": body.invalidate_all,
        },
    )
    return {
        "source": new,
        "corrections": impact,
        "scope": "Old approvals and assets are retained as history, not released as current. Review the updated source before new approval. No external recall or generation.",
    }


def approve_source(c, uid, sid, body):
    story, _ = access(c, uid, sid, {"owner", "editor"})
    if body.version != story["current_version"]:
        fail(409, "Only the current source version can be approved.")
    source = get_source(c, sid, body.version)
    if source["checksum"] != body.checksum:
        fail(409, "Review checksum does not match the exact source.")
    if not source["approved"]:
        c.execute(
            "INSERT INTO news_source_reviews VALUES(?,?,?,?,?)",
            (sid, body.version, body.checksum, uid, now()),
        )
        event(c, sid, uid, "source_approved", body.version, {"checksum": body.checksum})
    return get_source(c, sid, body.version)


def get_variant(c, sid, vid):
    r = c.execute(
        "SELECT * FROM news_variants WHERE story=? AND id=?", (sid, vid)
    ).fetchone()
    if r is None:
        fail(404, "Language script not found.")
    if audit_checksum(json.loads(r["payload"])) != r["checksum"]:
        fail(409, "Stored script checksum does not match its content.")
    return r


def current_source_for_variant(c, story, variant, *, approved=True):
    source = get_source(c, story["id"], story["current_version"])
    segment = segments(source).get(variant["segment_key"])
    if (
        not segment
        or segment_digest(source, segment) != variant["source_segment_digest"]
    ):
        fail(409, "Script is stale after a source correction.")
    if approved and not source["approved"]:
        fail(409, "The current source requires editorial approval.")
    head = active_variant(c, story["id"], variant["segment_key"], variant["language"])
    if not head or head["id"] != variant["id"]:
        fail(409, "A newer language script supersedes this version.")
    return source, segment


def script_approval(c, variant):
    r = c.execute(
        "SELECT reviewer,checksum,created FROM news_script_reviews WHERE variant=?",
        (variant["id"],),
    ).fetchone()
    return dict(r) if r and r["checksum"] == variant["checksum"] else None


def create_script(c, uid, sid, body):
    story, _ = access(c, uid, sid, {"owner", "editor"})
    if body.source_version != story["current_version"]:
        fail(409, "Source changed; refresh before creating a script.")
    if body.language not in json.loads(story["target_languages"]):
        fail(422, "Language is not in the story's target language list.")
    source = get_source(c, sid, body.source_version)
    if not source["approved"]:
        fail(409, "An editor must approve the current source first.")
    segment = segments(source).get(body.segment_key)
    if segment is None:
        fail(404, "Source segment not found.")
    previous = active_variant(c, sid, body.segment_key, body.language)
    version = previous["version"] if previous else 0
    if version != body.expected_previous_version:
        fail(409, "Language script changed; refresh before saving.")
    if version >= SCRIPT_LIMIT:
        fail(409, "Language script version limit reached.")
    check = script_screen(segment, body.text, body.bindings)
    source_digest = segment_digest(source, segment)
    payload = {
        "text": body.text,
        "bindings": body.bindings,
        "screen": check,
        "source_segment_digest": source_digest,
        "language": body.language,
        "segment_key": body.segment_key,
        "requested_delivery": body.delivery.model_dump(),
    }
    checksum = audit_checksum(payload)
    if previous and previous["checksum"] == checksum:
        fail(409, "Language script and source context are unchanged.")
    vid = ident()
    c.execute(
        "INSERT INTO news_variants VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            vid,
            sid,
            body.segment_key,
            body.language,
            version + 1,
            body.source_version,
            source_digest,
            dumps(payload),
            checksum,
            uid,
            now(),
        ),
    )
    event(
        c,
        sid,
        uid,
        "script_created",
        vid,
        {
            "checksum": checksum,
            "source_version": body.source_version,
            "language": body.language,
            "segment_key": body.segment_key,
            "requested_delivery": body.delivery.model_dump(),
        },
    )
    return variant_view(c, story, get_variant(c, sid, vid))


def approve_script(c, uid, sid, vid, body):
    story, _ = access(c, uid, sid, {"owner", "editor"})
    v = get_variant(c, sid, vid)
    current_source_for_variant(c, story, v)
    if body.checksum != v["checksum"]:
        fail(409, "Review checksum does not match the exact language script.")
    if json.loads(v["payload"])["screen"]["blocking"]:
        fail(
            409,
            "Resolve missing, ambiguous or numeric-mismatch claim bindings before approval.",
        )
    if not script_approval(c, v):
        c.execute(
            "INSERT INTO news_script_reviews VALUES(?,?,?,?)",
            (vid, body.checksum, uid, now()),
        )
        event(c, sid, uid, "script_approved", vid, {"checksum": body.checksum})
    return variant_view(c, story, v)


def variant_view(c, story, v):
    source = get_source(c, story["id"], story["current_version"])
    segment = segments(source).get(v["segment_key"])
    stale = not segment or segment_digest(source, segment) != v["source_segment_digest"]
    head = active_variant(c, story["id"], v["segment_key"], v["language"])
    current = head and head["id"] == v["id"]
    approved = script_approval(c, v)
    asset = latest_asset(c, v["id"])
    return {
        "id": v["id"],
        "story_id": v["story"],
        "segment_key": v["segment_key"],
        "language": v["language"],
        "version": v["version"],
        "source_version": v["source_version"],
        "source_segment_digest": v["source_segment_digest"],
        "checksum": v["checksum"],
        "payload": json.loads(v["payload"]),
        "created": v["created"],
        "actor": v["actor"],
        "script_approval": approved,
        "stale": bool(stale),
        "is_current": bool(current),
        "current_source_approved": source["approved"],
        "latest_asset_id": asset["id"] if asset else None,
    }


def create_invite(c, uid, sid, body):
    access(c, uid, sid, {"owner"})
    if (
        c.execute("SELECT count(*) FROM news_invites WHERE story=?", (sid,)).fetchone()[
            0
        ]
        >= 200
    ):
        fail(409, "Story invitation history limit reached.")
    if (
        c.execute(
            "SELECT count(*) FROM news_invites WHERE story=? AND expires>? AND revoked=0 AND claimed_by IS NULL",
            (sid, int(time.time())),
        ).fetchone()[0]
        >= 20
    ):
        fail(409, "Too many active invitations.")
    token = secrets.token_urlsafe(32)
    iid = ident()
    c.execute(
        "INSERT INTO news_invites(id,story,token_digest,role,expires,created) VALUES(?,?,?,?,?,?)",
        (iid, sid, digest(token), body.role, int(time.time()) + 86400, now()),
    )
    event(c, sid, uid, "invite_created", iid, {"role": body.role})
    return {
        "id": iid,
        "code": token,
        "role": body.role,
        "expires_in_seconds": 86400,
        "scope": "Manually share only with the intended editor/reviewer. Grants access to this private story and attached narration assets, not the owner's other data.",
    }


def claim_invite(c, uid, code):
    invite = c.execute(
        "SELECT * FROM news_invites WHERE token_digest=? AND revoked=0 AND expires>?",
        (digest(code), int(time.time())),
    ).fetchone()
    if not invite or invite["claimed_by"] is not None:
        fail(404, "Invitation unavailable.")
    sid = invite["story"]
    if is_archived(c, sid):
        fail(409, "Story is archived; invitation is unavailable until restored.")
    story = c.execute("SELECT owner FROM news_stories WHERE id=?", (sid,)).fetchone()
    if (
        story["owner"] == uid
        or c.execute(
            "SELECT 1 FROM news_members WHERE story=? AND user_id=?", (sid, uid)
        ).fetchone()
    ):
        fail(409, "You already have access to this story.")
    if (
        c.execute("SELECT count(*) FROM news_members WHERE story=?", (sid,)).fetchone()[
            0
        ]
        >= 20
    ):
        fail(409, "Story collaborator limit reached.")
    c.execute(
        "INSERT INTO news_members VALUES(?,?,?,?)", (sid, uid, invite["role"], now())
    )
    c.execute("UPDATE news_invites SET claimed_by=? WHERE id=?", (uid, invite["id"]))
    event(c, sid, uid, "invite_claimed", invite["id"], {"role": invite["role"]})
    return {"story_id": sid, "role": invite["role"]}


def revoke_member(c, uid, sid, member):
    access(c, uid, sid, {"owner"}, mutable=False)
    if not c.execute(
        "DELETE FROM news_members WHERE story=? AND user_id=?", (sid, member)
    ).rowcount:
        fail(404, "Story collaborator not found.")
    c.execute(
        "UPDATE news_invites SET revoked=1 WHERE story=? AND claimed_by=?",
        (sid, member),
    )
    event(c, sid, uid, "member_revoked", member)
    return {
        "revoked": True,
        "scope": "Future story access revoked; historical editorial attestations retained.",
    }
