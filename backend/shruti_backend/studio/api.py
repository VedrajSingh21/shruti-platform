"""Authenticated Voice Studio REST endpoints."""

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..auth import require_user
from ..config import foundation_ready
from ..foundation.assets import workspace
from ..foundation.capabilities import registry
from ..foundation.contracts import Id
from ..foundation.jobs import reserved_calls
from . import service as s
from .contracts import MAX_REQUESTS, Batch, Create, Edit, Generate, Plan, Regenerate

router = APIRouter(prefix="/api/v1/studio", tags=["Voice Studio"])
User = Depends(require_user)


@router.get("/models")
def models(request: Request, user=User):
    settings = request.app.state.settings
    return {
        "models": registry(settings)["speech_generation"]["models"],
        "live_enabled_for_account": foundation_ready(settings, user),
        "access_verified": False,
        "max_requests_per_batch": MAX_REQUESTS,
    }


@router.get("/voices")
def voices(request: Request, user=User, model: str = "bulbul:v3"):
    cap = registry(request.app.state.settings)["speech_generation"]["models"].get(model)
    if not cap:
        raise HTTPException(404, "Model not configured.")
    return {
        "model": model,
        "voices": cap["voices"],
        "languages": cap["languages"],
        "voice_languages": cap.get("voice_languages", {}),
    }


@router.post("/scripts", status_code=201)
def create(body: Create, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.save(c, request.app.state.settings, user["id"], body)


@router.get("/scripts")
def scripts(
    request: Request,
    user=User,
    workspace_id: Id | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
):
    with request.app.state.db.connect() as c:
        if workspace_id:
            workspace(c, user["id"], workspace_id)
        rows = c.execute(
            """SELECT s.id,s.workspace,s.current_version,s.created,s.updated,v.title FROM studio_scripts s JOIN studio_versions v ON v.script=s.id AND v.version=s.current_version WHERE s.owner=? AND (? IS NULL OR s.workspace=?) ORDER BY s.updated DESC,s.id LIMIT ? OFFSET ?""",
            (user["id"], workspace_id, workspace_id, limit, offset),
        ).fetchall()
        return {"items": [dict(r) for r in rows]}


@router.get("/scripts/{sid}")
def script(
    sid: Id, request: Request, user=User, version: int | None = Query(None, ge=1)
):
    with request.app.state.db.connect() as c:
        return s.script_view(c, s.owned_script(c, user["id"], sid), version)


@router.patch("/scripts/{sid}")
def edit(sid: Id, body: Edit, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.save(c, request.app.state.settings, user["id"], body, sid)


@router.post("/plan")
def plan(body: Plan, request: Request, user=User):
    with request.app.state.db.connect() as c:
        script = s.owned_script(c, user["id"], body.script_id)
        rev = s.version(c, script, body.version)
        parts = s.plan(
            request.app.state.settings, rev, body.positions, body.voice_override
        )
        return {
            "parts": parts,
            "requests": len(parts),
            "characters": sum(len(p["input"]["text"]) for p in parts),
            "remaining_local_request_slots": max(
                0, request.app.state.settings.foundation_call_cap - reserved_calls(c)
            ),
            "scope": "Local request count only; not provider credits or billing.",
        }


@router.post("/generate", status_code=202)
def generate(body: Generate, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        script = s.owned_script(c, user["id"], body.script_id)
        rev = s.version(c, script, body.version)
        entries = s.plan(
            request.app.state.settings, rev, body.positions, body.voice_override
        )
        return s.create_generation(
            c,
            request.app.state.settings,
            user,
            script,
            rev,
            body.idempotency_key,
            entries,
        )


@router.post("/generate-batch", status_code=202)
def batch(body: Batch, request: Request, user=User):
    if len(set(body.voices)) != len(body.voices) or body.voice_override:
        raise HTTPException(422, "Select distinct voices; omit single voice override.")
    with request.app.state.db.connect(write=True) as c:
        script = s.owned_script(c, user["id"], body.script_id)
        rev = s.version(c, script, body.version)
        plans = [
            s.plan(request.app.state.settings, rev, body.positions, v)
            for v in body.voices
        ]
        if sum(map(len, plans)) > MAX_REQUESTS:
            raise HTTPException(422, "Batch exceeds 20 provider requests.")
        # One transaction: insufficient request budget cannot leave a partially
        # accepted batch, regardless of how many voices were selected.
        items = [
            s.create_generation(
                c,
                request.app.state.settings,
                user,
                script,
                rev,
                body.idempotency_key + ":" + str(i),
                p,
            )
            for i, p in enumerate(plans)
        ]
        return {"items": items}


@router.post("/regenerate-segment", status_code=202)
def regenerate(body: Regenerate, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        parent = s.owned_generation(c, user["id"], body.generation_id)
        script = s.owned_script(c, user["id"], parent["script"])
        number = c.execute(
            "SELECT version FROM studio_versions WHERE id=?", (parent["revision"],)
        ).fetchone()[0]
        rev = s.version(c, script, number)
        old = s.checked_parts(c, parent)
        selected = set(body.positions)
        if not selected.issubset({p["position"] for p in old}):
            raise HTTPException(
                422, "Selected paragraph is not part of this generation."
            )
        entries = []
        reuse = {}
        for p in old:
            op = json.loads(p["input"])
            if p["position"] in selected:
                if body.voice_override:
                    op["voice"] = body.voice_override
            else:
                # Preserve unfinished/failed as well as successful old parts.
                # Only the explicitly selected paragraph incurs a new request.
                reuse[len(entries)] = p
            entries.append({"position": p["position"], "part": p["part"], "input": op})
        return s.create_generation(
            c,
            request.app.state.settings,
            user,
            script,
            rev,
            body.idempotency_key,
            entries,
            parent=parent["id"],
            reuse=reuse,
        )


@router.get("/generations")
def generations(
    request: Request,
    user=User,
    script_id: Id | None = None,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0, le=10000),
):
    with request.app.state.db.connect() as c:
        if script_id:
            s.owned_script(c, user["id"], script_id)
        return {
            "items": [
                s.generation_view(c, dict(r))
                for r in c.execute(
                    "SELECT * FROM studio_generations WHERE owner=? AND (? IS NULL OR script=?) ORDER BY created DESC,id LIMIT ? OFFSET ?",
                    (user["id"], script_id, script_id, limit, offset),
                )
            ]
        }


@router.get("/generations/{gid}")
def generation(gid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return s.generation_view(c, s.owned_generation(c, user["id"], gid))


@router.post("/generations/{gid}/retry-storage")
def retry_storage(gid: Id, request: Request, user=User):
    # No provider operation: only retry local import/assembly of retained bytes.
    with request.app.state.db.connect(write=True) as c:
        s.owned_generation(c, user["id"], gid)
        c.execute(
            "UPDATE studio_generation_segments SET storage_error=NULL WHERE generation=? AND audio_asset IS NULL",
            (gid,),
        )
        c.execute(
            "UPDATE studio_generations SET assembly_error=NULL WHERE id=? AND assembled_asset IS NULL",
            (gid,),
        )
        return {"status": "queued_local_storage_only"}
