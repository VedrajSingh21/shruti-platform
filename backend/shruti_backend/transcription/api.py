"""Private transcription API and versioned export surface."""

import json
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from ..auth import require_user
from ..config import foundation_ready
from ..foundation.capabilities import registry
from ..foundation.contracts import Id
from ..foundation.jobs import cancel, reserved_calls
from . import service as s
from . import versions as v
from .contracts import Edit, Plan, Rendition, Retry, Submit

router = APIRouter(prefix="/api/v1", tags=["Transcription"])
User = Depends(require_user)


@router.get("/transcription/capabilities")
def capabilities(request: Request, user=User):
    settings = request.app.state.settings
    return {
        "model": "saaras:v4",
        **registry(settings)["speech_recognition"]["models"]["saaras:v4"],
        "live_enabled_for_account": foundation_ready(settings, user),
        "max_chunked_seconds": 1200,
        "max_batch_bytes": 16 * 1024 * 1024,
        "remaining_local_request_slots": None,
    }


@router.post("/transcription/plan")
def plan(body: Plan, request: Request, user=User):
    settings = request.app.state.settings
    with request.app.state.db.connect() as c:
        row, bounds, _cfg, _sha = s.plan(c, settings, user, body)
        return {
            "asset_id": row["id"],
            "duration_ms": s.frame_ms(bounds[-1][1]),
            "requests": len(bounds),
            "transport": "batch"
            if body.batch
            else ("rest" if len(bounds) == 1 else "rest_chunks"),
            "remaining_local_request_slots": max(
                0, settings.foundation_call_cap - reserved_calls(c)
            ),
            "parts": [
                {"start_ms": s.frame_ms(a), "end_ms": s.frame_ms(b)} for a, b in bounds
            ],
            "scope": "Request reservations are not provider costs or credit balance.",
        }


@router.post("/transcription/jobs", status_code=202)
def submit(body: Submit, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.submit(c, request.app.state.settings, user, body)


@router.get("/transcription/jobs")
def jobs(
    request: Request,
    user=User,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0, le=10000),
):
    with request.app.state.db.connect() as c:
        return {
            "items": [
                s.request_view(c, dict(r))
                for r in c.execute(
                    "SELECT * FROM transcription_requests WHERE owner=? ORDER BY created DESC,id LIMIT ? OFFSET ?",
                    (user["id"], limit, offset),
                )
            ]
        }


@router.get("/transcription/jobs/{rid}")
def job(rid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return s.request_view(c, s.request_row(c, user["id"], rid), True)


@router.post("/transcription/jobs/{rid}/cancel")
def cancel_job(rid: Id, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        row = s.request_row(c, user["id"], rid)
        for jid in {p["job"] for p in s.parts(c, row)}:
            cancel(c, user["id"], jid)
        return s.request_view(c, row)


@router.post("/transcription/jobs/{rid}/retry-failed", status_code=202)
def retry_failed(rid: Id, body: Retry, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.retry_failed(c, request.app.state.settings, user, rid, body)


@router.post("/transcription/jobs/{rid}/retry-storage")
def retry_storage(rid: Id, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        s.request_row(c, user["id"], rid)
        c.execute(
            "UPDATE transcription_requests SET materialization_error=NULL WHERE id=?",
            (rid,),
        )
        return {"status": "queued_local_storage_only"}


@router.get("/transcripts")
def transcripts(
    request: Request,
    user=User,
    q: str = Query("", max_length=200),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
):
    with request.app.state.db.connect() as c:
        return {
            "items": [
                dict(r)
                for r in c.execute(
                    """SELECT t.id,t.current_version,t.updated,r.source_asset AS asset_id,v.title,v.kind,v.language
           FROM transcripts t JOIN transcript_versions v ON v.transcript=t.id AND v.version=t.current_version JOIN transcription_requests r ON r.id=t.request
           WHERE t.owner=? AND (?='' OR instr(lower(v.title),lower(?))>0 OR instr(lower(v.text),lower(?))>0)
           ORDER BY t.updated DESC,t.id LIMIT ? OFFSET ?""",
                    (user["id"], q, q, q, limit, offset),
                )
            ]
        }


@router.get("/transcripts/{tid}")
def transcript(
    tid: Id, request: Request, user=User, version: int | None = Query(None, ge=1)
):
    with request.app.state.db.connect() as c:
        return v.detail(c, v.owned(c, user["id"], tid), version)


@router.patch("/transcripts/{tid}")
def edit(tid: Id, body: Edit, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return v.edit(c, user["id"], tid, body)


@router.post("/transcripts/{tid}/renditions", status_code=201)
def rendition(tid: Id, body: Rendition, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return v.rendition(c, user["id"], tid, body)


@router.get("/transcripts/{tid}/export")
def export(
    tid: Id,
    request: Request,
    user=User,
    format: Literal["txt", "json", "srt", "vtt"] = "txt",
    version: int | None = Query(None, ge=1),
):
    with request.app.state.db.connect() as c:
        row, req = v.verified_source(c, user["id"], tid)
        rev = v.revision(c, row, version)
        if format == "json":
            rev = {
                **rev,
                "transcript_id": tid,
                "source_asset": req["source_asset"],
                "source_checksum": req["source_sha"],
                "analysis_checksum": req["analysis_sha"],
                "duration_ms": req["duration_ms"],
                "configuration": json.loads(req["configuration"]),
            }
        content, mime = v.export(rev, req["duration_ms"], format)
    return Response(
        content,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="transcript-{tid}-v{rev["version"]}.{format}"',
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )
