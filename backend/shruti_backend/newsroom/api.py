"""Authenticated editorial backend; no provider calls or public publishing."""

from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from ..auth import require_user
from ..db import digest, dumps
from ..foundation.schema import SCHEMA_VERSION
from . import correction as corr
from . import production as prod
from . import service as svc
from .contracts import (
    ApplyCorrection,
    ApproveScript,
    ApproveSource,
    AttachAudio,
    AudioReview,
    ClaimCandidates,
    ClaimInvite,
    Confirm,
    GenerationDraft,
    InviteInput,
    ReleaseInput,
    RevisionInput,
    ScriptInput,
    StoryInput,
    TranscriptInput,
)
from .verification import candidates

router = APIRouter(prefix="/api/v1/newsroom", tags=["newsroom"])
User = Depends(require_user)
EXPORT_SLOT = threading.BoundedSemaphore(1)


def db(request):
    return request.app.state.db


@router.get("/capabilities")
def capabilities():
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "private_editorial_workspace",
        "provider_calls": 0,  # Capability discovery itself never dispatches.
        "provider_access": "explicit gated shared jobs only",
        "source_intelligence": "source-linked deterministic candidates and gated 105B suggestions; editor review required",
        "narration": "attached recordings and gated real provider edition generation",
        "verification": "literal/numeric screens plus editorial listening",
        "publication": "private versioned release packages only",
        "scope": "Source fidelity, not independent truth verification.",
    }


@router.post("/claim-candidates")
def claim_candidates(body: ClaimCandidates, request: Request, user=User):
    return {
        "candidates": candidates(body.text),
        "scope": "Deterministic numeric candidates only; no automatic recognition of all facts, no provider request. Editor must confirm source claims.",
    }


@router.get("/stories")
def stories(
    request: Request,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user=User,
):
    with db(request).connect() as c:
        return svc.list_stories(c, user["id"], limit, offset)


@router.post("/stories", status_code=201)
def create_story(body: StoryInput, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return svc.create_story(c, user["id"], body)


@router.get("/stories/{sid}")
def story(sid: str, request: Request, user=User):
    with db(request).connect() as c:
        c.execute("BEGIN")
        return prod.story_detail(c, user["id"], sid)


@router.get("/stories/{sid}/sources")
def sources(sid: str, request: Request, user=User):
    with db(request).connect() as c:
        svc.access(c, user["id"], sid)
        return [
            svc.get_source(c, sid, r[0])
            for r in c.execute(
                "SELECT version FROM news_sources WHERE story=? ORDER BY version DESC",
                (sid,),
            )
        ]


@router.get("/stories/{sid}/sources/{version}")
def source(sid: str, version: int, request: Request, user=User):
    with db(request).connect() as c:
        svc.access(c, user["id"], sid)
        return svc.get_source(c, sid, version)


@router.post("/stories/{sid}/sources", status_code=201)
def revise(sid: str, body: RevisionInput, request: Request, user=User):
    with db(request).connect(write=True) as c:
        result = svc.change_source(c, user["id"], sid, body)
        # Return the exact current editor view in the same transaction. The UI
        # need not make a second network request or display an old revision.
        return {**result, "story": prod.story_detail(c, user["id"], sid)}


@router.post("/stories/{sid}/sources/approve")
def approve_source(sid: str, body: ApproveSource, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return svc.approve_source(c, user["id"], sid, body)


@router.get("/stories/{sid}/variants")
def variants(
    sid: str,
    request: Request,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user=User,
):
    with db(request).connect() as c:
        c.execute("BEGIN")
        s, _ = svc.access(c, user["id"], sid)
        rows = c.execute(
            "SELECT * FROM news_variants WHERE story=? ORDER BY created DESC,id LIMIT ? OFFSET ?",
            (sid, limit, offset),
        ).fetchall()
        count = c.execute(
            "SELECT count(*) FROM news_variants WHERE story=?", (sid,)
        ).fetchone()[0]
        return {
            "items": [svc.variant_view(c, s, v) for v in rows],
            "total": count,
            "limit": limit,
            "offset": offset,
        }


@router.post("/stories/{sid}/variants", status_code=201)
def script(sid: str, body: ScriptInput, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return svc.create_script(c, user["id"], sid, body)


@router.get("/stories/{sid}/variants/{vid}")
def variant(sid: str, vid: str, request: Request, user=User):
    with db(request).connect() as c:
        c.execute("BEGIN")
        s, _ = svc.access(c, user["id"], sid)
        v = svc.get_variant(c, sid, vid)
        result = svc.variant_view(c, s, v)
        result["assets"] = [
            prod.asset_view(c, a)
            for a in c.execute(
                "SELECT * FROM news_assets WHERE story=? AND variant=? ORDER BY sequence DESC",
                (sid, vid),
            )
        ]
        return result


@router.post("/stories/{sid}/variants/{vid}/approve")
def approve_script(
    sid: str, vid: str, body: ApproveScript, request: Request, user=User
):
    with db(request).connect(write=True) as c:
        return svc.approve_script(c, user["id"], sid, vid, body)


@router.post("/stories/{sid}/variants/{vid}/audio", status_code=201)
def attach_audio(sid: str, vid: str, body: AttachAudio, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return prod.attach_audio(c, user["id"], sid, vid, body)


@router.get("/stories/{sid}/assets/{aid}")
def asset(sid: str, aid: str, request: Request, user=User):
    with db(request).connect() as c:
        c.execute("BEGIN")
        svc.access(c, user["id"], sid)
        row = prod.get_asset(c, sid, aid)
        result = prod.asset_view(c, row)
        _, report = prod.asset_bytes(c, row)
        # Actual acoustic analysis (without exposing the producer's other workspace).
        result["anatomy"] = report
        result["screen_history"] = [
            prod.screen_view(r)
            for r in c.execute(
                "SELECT * FROM news_screens WHERE asset=? ORDER BY sequence", (aid,)
            )
        ]
        result["review_history"] = [
            prod.review_view(r)
            for r in c.execute(
                "SELECT * FROM news_audio_reviews WHERE asset=? ORDER BY sequence",
                (aid,),
            )
        ]
        return result


@router.get("/stories/{sid}/assets/{aid}/wav")
def listen(sid: str, aid: str, request: Request, user=User):
    with db(request).connect(write=True) as c:
        audio, sha = prod.record_served(c, user["id"], sid, aid)
    return Response(
        audio,
        media_type="audio/wav",
        headers={"X-Shruti-Audio-Sha256": sha, "Cache-Control": "no-store"},
    )


@router.post("/stories/{sid}/assets/{aid}/screen", status_code=201)
def screen(sid: str, aid: str, body: TranscriptInput, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return prod.create_screen(c, user["id"], sid, aid, body)


@router.post("/stories/{sid}/assets/{aid}/review", status_code=201)
def review(sid: str, aid: str, body: AudioReview, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return prod.review_audio(c, user["id"], sid, aid, body)


@router.get("/stories/{sid}/corrections")
def corrections(sid: str, request: Request, user=User):
    with db(request).connect() as c:
        c.execute("BEGIN")
        s, _ = svc.access(c, user["id"], sid)
        return {
            "items": prod.corrections(c, s),
            "scope": "Affected segment and language versions; archived approvals and audio remain unchanged. External publication cannot be recalled automatically.",
        }


@router.get("/stories/{sid}/next-action")
def next_action(sid: str, request: Request, user=User):
    with db(request).connect() as c:
        c.execute("BEGIN")
        s, _ = svc.access(c, user["id"], sid)
        source, states = prod.current_status(c, s)
        if not source["approved"]:
            return {
                "action": "approve_source",
                "source_version": source["version"],
                "checksum": source["checksum"],
                "scope": "Editorial approval required; no calls made.",
            }
        priorities = [
            "evidence_integrity_problem",
            "stale_source",
            "needs_script",
            "needs_script_review",
            "needs_audio",
            "needs_transcript",
            "needs_correction",
            "unresolved",
            "needs_audio_review",
        ]
        pending = sorted(
            [i for i in states if i["state"] != "approved"],
            key=lambda r: (
                priorities.index(r["state"])
                if r["state"] in priorities
                else len(priorities)
            ),
        )
        return {
            "action": pending[0]["state"] if pending else "prepare_private_release",
            "target": pending[0] if pending else None,
            "pending_count": len(pending),
            "scope": "Deterministic editorial state suggestion. Human review and separate private release confirmation are required. No provider request.",
        }


@router.post("/stories/{sid}/invites", status_code=201)
def invite(sid: str, body: InviteInput, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return svc.create_invite(c, user["id"], sid, body)


@router.post("/invites/claim")
def claim(body: ClaimInvite, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return svc.claim_invite(c, user["id"], body.code)


@router.get("/stories/{sid}/members")
def members(sid: str, request: Request, user=User):
    with db(request).connect() as c:
        svc.access(c, user["id"], sid, {"owner"}, mutable=False)
        rows = c.execute(
            "SELECT user_id,role,created FROM news_members WHERE story=? ORDER BY created,user_id",
            (sid,),
        ).fetchall()
        invites = c.execute(
            "SELECT id,role,expires,claimed_by,revoked,created FROM news_invites WHERE story=? ORDER BY created DESC,id",
            (sid,),
        ).fetchall()
        return {
            "members": [dict(x) for x in rows],
            "invitations": [dict(x) for x in invites],
        }


@router.post("/stories/{sid}/members/{member}/revoke")
def revoke(sid: str, member: str, body: Confirm, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return svc.revoke_member(c, user["id"], sid, member)


@router.post("/stories/{sid}/invites/{iid}/revoke")
def revoke_invite(sid: str, iid: str, body: Confirm, request: Request, user=User):
    with db(request).connect(write=True) as c:
        svc.access(c, user["id"], sid, {"owner"}, mutable=False)
        if not c.execute(
            "UPDATE news_invites SET revoked=1 WHERE story=? AND id=? AND claimed_by IS NULL",
            (sid, iid),
        ).rowcount:
            svc.fail(
                404,
                "Unclaimed invitation not found. Revoke membership for a claimed invitation.",
            )
        svc.event(c, sid, user["id"], "invite_revoked", iid)
        return {"revoked": True}


@router.get("/stories/{sid}/audit")
def audit(
    sid: str,
    request: Request,
    before: int = Query(2147483647, ge=1),
    limit: int = Query(50, ge=1, le=100),
    user=User,
):
    with db(request).connect() as c:
        svc.access(c, user["id"], sid)
        rows = c.execute(
            "SELECT * FROM news_events WHERE story=? AND id<? ORDER BY id DESC LIMIT ?",
            (sid, before, limit),
        ).fetchall()
        return {
            "items": [{**dict(r), "detail": json.loads(r["detail"])} for r in rows],
            "next_before": rows[-1]["id"] if len(rows) == limit else None,
        }


@router.get("/stories/{sid}/release-plan")
def release_plan(sid: str, request: Request, user=User):
    if not EXPORT_SLOT.acquire(False):
        svc.fail(409, "Editorial export worker busy. Try again shortly.")
    try:
        with db(request).connect() as c:
            c.execute("BEGIN")
            story, _ = svc.access(c, user["id"], sid, {"owner", "editor"})
            return prod.prepare_release(c, story)
    finally:
        EXPORT_SLOT.release()


@router.post("/stories/{sid}/releases", status_code=201)
def release(sid: str, body: ReleaseInput, request: Request, user=User):
    if not EXPORT_SLOT.acquire(False):
        svc.fail(409, "Editorial export worker busy. Try again shortly.")
    try:
        with db(request).connect(write=True) as c:
            return prod.create_release(c, user["id"], sid, body)
    finally:
        EXPORT_SLOT.release()


@router.get("/stories/{sid}/releases/{rid}")
def release_detail(sid: str, rid: str, request: Request, user=User):
    if not EXPORT_SLOT.acquire(False):
        svc.fail(409, "Editorial export worker busy. Try again shortly.")
    try:
        with db(request).connect() as c:
            c.execute("BEGIN")
            story, _ = svc.access(c, user["id"], sid)
            return prod.release_view(c, story, prod.get_release(c, sid, rid))
    finally:
        EXPORT_SLOT.release()


@router.get("/stories/{sid}/releases/{rid}/export")
def release_export(sid: str, rid: str, request: Request, user=User):
    payload = release_detail(sid, rid, request, user)
    # Historical manifests remain readable but carry a current stale/correction flag.
    return Response(
        dumps(payload),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="shruti-editorial-{payload["id"]}.json"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/stories/{sid}/releases/{rid}/audio/{language}")
def release_audio(sid: str, rid: str, language: str, request: Request, user=User):
    if not EXPORT_SLOT.acquire(False):
        svc.fail(409, "Editorial export worker busy. Try again shortly.")
    try:
        with db(request).connect() as c:
            c.execute("BEGIN")
            story, _ = svc.access(
                c, user["id"], sid, {"owner", "editor"}, mutable=False
            )
            raw = prod.release_audio(c, story, prod.get_release(c, sid, rid), language)
        return Response(
            raw,
            media_type="audio/wav",
            headers={
                "Content-Disposition": f'attachment; filename="shruti-{rid}-{language}.wav"',
                "X-Shruti-Audio-Sha256": digest(raw),
                "Cache-Control": "no-store",
            },
        )
    finally:
        EXPORT_SLOT.release()


@router.get("/stories/{sid}/corrections/{cid}/proposals")
def correction_proposals(sid: str, cid: str, request: Request, user=User):
    with db(request).connect() as c:
        c.execute("BEGIN")
        return corr.proposals(c, user["id"], sid, cid)


@router.post("/stories/{sid}/corrections/{cid}/apply", status_code=201)
def apply_correction(
    sid: str, cid: str, body: ApplyCorrection, request: Request, user=User
):
    with db(request).connect(write=True) as c:
        return corr.apply(c, user["id"], sid, cid, body)


@router.post("/stories/{sid}/variants/{vid}/generation-draft", status_code=201)
def prepare_generation(
    sid: str, vid: str, body: GenerationDraft, request: Request, user=User
):
    with db(request).connect(write=True) as c:
        return prod.generation_draft(c, user["id"], sid, vid, body)


@router.get("/stories/{sid}/generation-drafts/{gid}")
def generation_detail(sid: str, gid: str, request: Request, user=User):
    with db(request).connect() as c:
        svc.access(c, user["id"], sid)
        return prod.generation_view(c, sid, gid)
