"""Private, immutable contextual evidence; explicit provider authorizations only."""

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from ..audio_library import store as audio
from ..auth import require_user
from ..config import foundation_ready
from ..db import digest, dumps, now
from ..foundation.contracts import Id
from ..foundation.jobs import reserved_calls
from . import service as s
from .contracts import (
    Apply,
    ClaimInvite,
    Invite,
    Plan,
    Regenerate,
    Retest,
    Review,
    Revoke,
    Run,
    Suggest,
)

router = APIRouter(prefix="/api/v1/verification", tags=["Speech verification"])
User = Depends(require_user)


@router.get("/capabilities")
def caps(request: Request, user=User):
    return {
        "algorithm": s.ALGORITHM,
        "live_enabled_for_account": foundation_ready(request.app.state.settings, user),
        "scope": "ASR evidence only, independent human review required.",
    }


@router.get("/generations")
def generations(request: Request, user=User, asset_id: Id | None = None):
    from ..studio import service as studio

    with request.app.state.db.connect() as c:
        a = audio.owned(c, user["id"], asset_id) if asset_id else None
        root = a
        for _ in range(50):
            if not root or root["source_type"] != "processed" or not root["parent"]:
                break
            root = audio.owned(c, user["id"], root["parent"])
        target = root["id"] if root else None
        rows = c.execute(
            """SELECT * FROM studio_generations g WHERE owner=? AND
          (? IS NULL OR assembled_asset=? OR EXISTS(SELECT 1 FROM studio_generation_segments p WHERE p.generation=g.id AND p.audio_asset=?))
          ORDER BY created DESC,id LIMIT 50""",
            (user["id"], target, target, target),
        ).fetchall()
        items = []
        for g in rows:
            try:
                view = studio.generation_view(c, dict(g))
                view["assets"] = list(
                    dict.fromkeys(
                        [x["audio_asset"] for x in view["parts"] if x["audio_asset"]]
                        + ([view["assembled_asset"]] if view["assembled_asset"] else [])
                    )
                )
                if view["assets"]:
                    items.append(view)
            except Exception as exc:
                # Don't expose error payloads from corrupt generation entries.
                if not isinstance(exc, s.HTTPException):
                    raise
        return {"items": items}


@router.get("")
def listing(
    request: Request,
    user=User,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
):
    with request.app.state.db.connect() as c:
        rows = c.execute(
            """SELECT id,created,story,asset,result_checksum,input FROM speech_verification_runs r
           WHERE owner=? OR (story IS NOT NULL AND json_extract(input,'$.share_with_story_reviewers')=1 AND
           (EXISTS(SELECT 1 FROM news_members m WHERE m.story=r.story AND m.user_id=?) OR EXISTS(SELECT 1 FROM news_stories s WHERE s.id=r.story AND s.owner=?)))
           OR (story IS NULL AND EXISTS(SELECT 1 FROM speech_verification_invites i WHERE i.run=r.id AND i.reviewer=? AND i.revoked=0 AND i.expires>strftime('%s','now')))
           ORDER BY created DESC,id LIMIT ? OFFSET ?""",
            (user["id"], user["id"], user["id"], user["id"], limit, offset),
        )
        return {"items": [{**dict(r), "input": None} for r in rows]}


@router.post("/plan")
def plan(body: Plan, request: Request, user=User):
    with request.app.state.db.connect() as c:
        p = s.make_plan(c, request.app.state.settings, user, body)
        return {
            "plan": p,
            "checksum": digest(dumps(p)),
            "remaining_local_request_slots": max(
                0, request.app.state.settings.foundation_call_cap - reserved_calls(c)
            ),
        }


@router.post("/run", status_code=202)
def run(body: Run, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.submit(c, request.app.state.settings, user, body)


@router.post("/{rid}/materialize")
def materialize(rid: Id, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        row = s.load(c, user, rid)
        if row["owner"] != user["id"]:
            s.fail(403, "Only the producer can collect completed results.")
        s.refresh(c, row)
        return s.view(c, user, s.load(c, user, rid))


@router.get("/{rid}")
def detail(rid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return s.view(c, user, s.load(c, user, rid))


@router.get("/{rid}/findings")
def findings(rid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return s.view(c, user, s.load(c, user, rid))["findings"]


@router.get("/{rid}/audio")
def play(rid: Id, request: Request, user=User):
    # Scope audio to this exact explicitly shared verification, never reveal another owner's library.
    db = request.app.state.db
    with db.connect(write=True) as c:
        row = s.load(c, user, rid)
        p = s.check_json(row["input"], row["input_checksum"])
        a = audio.owned(c, row["owner"], row["asset"], row["workspace"])
        audio.verify_version(c, a)
        if a["checksum"] != p["audio_checksum"]:
            s.fail(409, "Playback audio integrity changed.")
        uid, aid = row["owner"], row["asset"]
        response = audio.streaming(
            db,
            uid,
            aid,
            request.headers.get("range"),
            original=True,
            if_range=request.headers.get("if-range"),
        )
        c.execute(
            """INSERT INTO speech_verification_served VALUES(?,?,?,?)
             ON CONFLICT(run,listener) DO UPDATE SET asset_checksum=excluded.asset_checksum,created=excluded.created""",
            (rid, user["id"], a["checksum"], now()),
        )
        return response


@router.post("/findings/{fid}/review")
def review(fid: Id, body: Review, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.review(c, user, fid, body)


@router.post("/findings/{fid}/suggest-correction", status_code=201)
def suggest(fid: Id, body: Suggest, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.propose(c, request.app.state.settings, user, fid, body)


@router.get("/findings/{fid}/corrections/{cid}")
def correction(fid: Id, cid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        _, _, cr, p = s.correction_row(c, user, fid, cid)
        return s.correction_view(cr, p)


@router.post("/findings/{fid}/apply-correction")
def apply(fid: Id, body: Apply, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.apply(c, user, fid, body)


@router.post("/findings/{fid}/regenerate", status_code=202)
def regenerate(fid: Id, body: Regenerate, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.regenerate(c, request.app.state.settings, user, fid, body)


@router.post("/findings/{fid}/retest")
def retest(fid: Id, body: Retest, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.retest(c, request.app.state.settings, user, fid, body)


@router.get("/{rid}/report")
def report(rid: Id, request: Request, user=User, research_pair_id: Id | None = None):
    with request.app.state.db.connect() as c:
        row = s.load(c, user, rid)
        result = s.view(c, user, row)
        repeats = []
        for x in c.execute(
            "SELECT id FROM speech_verification_runs WHERE parent=? ORDER BY created,id",
            (rid,),
        ):
            try:
                child = s.load(c, user, x["id"])
            except s.HTTPException as e:
                if e.status_code == 404:
                    continue
                raise
            repeats.append(s.view(c, user, child))
        result["correction_retest_runs"] = repeats
        result["repeat_scope"] = (
            "These are explicit correction retests, not independent randomized Beta Tester trials. Use the existing research experiment workflow for controlled baseline/variant and fresh confirmation trials."
        )
        if research_pair_id:
            if row["owner"] != user["id"]:
                s.fail(403, "Controlled research evidence is owner-only.")
            from ..research import pair_detail

            try:
                pair = pair_detail(research_pair_id, request, user)
            except LookupError:
                s.fail(404, "Owned controlled pair not found.")
            result["separately_selected_controlled_pair"] = {
                "experiment_id": research_pair_id,
                "screening_runs": pair["runs"],
                "screening_listening": pair["listening"],
                "fresh_confirmation": pair["confirmation"],
                "scope": "Separately selected research pair, not evidence about this verification recording. Existing confirmation threshold/raw outcomes, without claiming a population rate.",
            }
        return Response(
            dumps(result),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="verification-{rid}.json"',
                "Cache-Control": "private, no-store",
            },
        )


@router.post("/{rid}/invite", status_code=201)
def invite(rid: Id, body: Invite, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.invite(c, user, rid)


@router.get("/{rid}/invites")
def invitations(rid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        row = s.load(c, user, rid)
        if row["owner"] != user["id"]:
            s.fail(403, "Invite history is owner-only.")
        return {
            "items": [
                dict(x)
                for x in c.execute(
                    "SELECT id,expires,reviewer,revoked,created FROM speech_verification_invites WHERE run=? ORDER BY created,id",
                    (rid,),
                )
            ]
        }


@router.post("/invites/claim")
def claim_invite(body: ClaimInvite, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.claim_invite(c, user, body.code)


@router.post("/{rid}/invites/{iid}/revoke")
def revoke(rid: Id, iid: Id, body: Revoke, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.revoke(c, user, rid, iid)
