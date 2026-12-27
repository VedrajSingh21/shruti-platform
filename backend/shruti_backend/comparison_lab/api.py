"""Real library comparison API. Legacy comparison routes remain unchanged."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from ..auth import require_user
from ..db import digest, dumps
from . import audition, blind, service
from .contracts import Annotation, BlindClaim, BlindInvite, BlindReview, Id, Loudness, ProfileImport, Review, Run

router = APIRouter(prefix="/api/v1/comparison", tags=["Voice Comparison Lab"])
User = Depends(require_user)


@router.get("")
def reports(request: Request, user=User):
    with request.app.state.db.connect() as c:
        items = []
        for r in c.execute(
            "SELECT id,created,payload,payload_sha FROM comparison_lab_reports WHERE owner=? ORDER BY created DESC,id",
            (user["id"],),
        ):
            import json

            p = json.loads(r["payload"])
            if digest(dumps(p)) != r["payload_sha"]:
                service.fail(409, "Comparison report checksum mismatch.")
            items.append(
                {
                    "id": r["id"],
                    "created": r["created"],
                    "title": p["title"],
                    "mode": p["mode"],
                    "input_count": len(p["inputs"]),
                }
            )
        return {"items": items}


@router.get("/profiles/{pid}/inputs")
def profile_inputs(pid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return service.profile_samples(c, user["id"], pid)


@router.post("/profiles/{pid}/inputs")
def profile_asset(pid: Id, body: ProfileImport, request: Request, user=User):
    return service.resolve_profile(
        request.app.state.db, request.app.state.settings, user["id"], pid, body
    )


@router.get("/recordings/{aid}/transcripts")
def recording_transcripts(aid: Id, request: Request, user=User):
    from ..audio_library.store import owned, verify_version

    with request.app.state.db.connect() as c:
        row = owned(c, user["id"], aid)
        verify_version(c, row)
        items = [
            dict(r)
            for r in c.execute(
                """
          SELECT t.id,t.current_version,r.source_asset AS asset_id,v.title,v.kind
          FROM transcripts t JOIN transcription_requests r ON r.id=t.request
          JOIN transcript_versions v ON v.transcript=t.id AND v.version=t.current_version
          WHERE t.owner=? AND r.source_asset=? ORDER BY t.updated DESC,t.id LIMIT 100
        """,
                (user["id"], aid),
            )
        ]
        return {"items": items}


@router.post("/run", status_code=201)
def run(body: Run, request: Request, user=User):
    return service.snapshot(
        request.app.state.db, request.app.state.settings, user["id"], body
    )


@router.post("/blind/claim")
def claim_blind(body: BlindClaim, request: Request, user=User):
    return blind.claim(request.app.state.db, user["id"], body)


@router.get("/blind/{iid}")
def blind_detail(iid: Id, request: Request, user=User):
    return blind.detail(request.app.state.db, user["id"], iid)


@router.head("/blind/{iid}/audio/{slot}", include_in_schema=False)
@router.get("/blind/{iid}/audio/{slot}")
def blind_audio(iid: Id, slot: Literal["A", "B"], request: Request, user=User):
    return blind.playback(request.app.state.db, user["id"], iid, slot, request)


@router.post("/blind/{iid}/submit")
def submit_blind(iid: Id, body: BlindReview, request: Request, user=User):
    return blind.submit(request.app.state.db, user["id"], iid, body)


@router.post("/{cid}/blind-sessions", status_code=201)
def create_blind(cid: Id, body: BlindInvite, request: Request, user=User):
    return blind.create(request.app.state.db, user["id"], cid, body)


@router.get("/{cid}/blind-sessions")
def blind_sessions(cid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return {"items": blind.owner_history(c, user["id"], cid)}


@router.post("/{cid}/blind-sessions/{iid}/revoke")
def revoke_blind(cid: Id, iid: Id, request: Request, user=User):
    return blind.revoke(request.app.state.db, user["id"], cid, iid)


@router.get("/{cid}")
def report(
    cid: Id,
    request: Request,
    revision: int | None = Query(default=None, ge=0, le=500),
    user=User,
):
    return service.detail(request.app.state.db, user["id"], cid, revision)


@router.post("/{cid}/annotations", status_code=201)
def annotation(cid: Id, body: Annotation, request: Request, user=User):
    return service.observe(request.app.state.db, user["id"], cid, "annotation", body)


@router.post("/{cid}/review", status_code=201)
def review(cid: Id, body: Review, request: Request, user=User):
    return service.observe(request.app.state.db, user["id"], cid, "review", body)


@router.get("/{cid}/export")
def export(
    cid: Id,
    request: Request,
    revision: int | None = Query(default=None, ge=0, le=500),
    user=User,
):
    p = service.detail(request.app.state.db, user["id"], cid, revision)
    doc = {
        "format": "shruti-private-comparison-v1",
        "payload": p,
        "payload_sha256": digest(dumps(p)),
    }
    return Response(
        dumps(doc),
        media_type="application/json",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="shruti-comparison-{cid}.json"',
        },
    )


@router.post("/{cid}/loudness-match", status_code=201)
def loudness(cid: Id, body: Loudness, request: Request, user=User):
    return audition.build(
        request.app.state.db, request.app.state.settings, user["id"], cid
    )


@router.head("/{cid}/audition/{pid}", include_in_schema=False)
@router.get("/{cid}/audition/{pid}")
def playback(cid: Id, pid: Id, request: Request, user=User):
    return audition.stream(request.app.state.db, user["id"], cid, pid, request)
