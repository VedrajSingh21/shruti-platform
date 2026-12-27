"""Authenticated shared infrastructure API; existing research APIs stay compatible."""

import json
import sqlite3
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import Response

from ..auth import require_user
from ..config import foundation_ready
from ..db import digest, ident, now
from .assets import MAX_ASSET, asset, public_asset, put, read, workspace
from .capabilities import registry
from .contracts import Id, ImportAudio, Submit, WorkspaceInput
from .jobs import enqueue
from .schema import SCHEMA_VERSION

router = APIRouter(prefix="/api/v1", tags=["shared foundation"])
User = Depends(require_user)


@router.get("/capabilities")
def capabilities(request: Request, user=User):
    settings = request.app.state.settings
    operations = registry(settings)
    with request.app.state.db.connect() as c:
        observed = {
            (r["operation"], r["model_alias"]): r["n"]
            for r in c.execute(
                "SELECT operation,model_alias,count(*) AS n FROM shared_jobs WHERE owner=? AND status='completed' GROUP BY operation,model_alias",
                (user["id"],),
            )
        }
    for operation, entry in operations.items():
        for model, cap in entry["models"].items():
            cap["validated_successes"] = observed.get((operation, model), 0)
    return {
        "schema_version": SCHEMA_VERSION,
        "provider": "sarvam",
        "operations": operations,
        "live_enabled_for_account": foundation_ready(settings, user),
        "credentials_configured": bool(settings.provider_key)
        if foundation_ready(settings, user)
        else False,
        "historical_access_observed": bool(observed),
        "current_access_verified": False,
        "authorized_live_operations": list(settings.foundation_operations)
        if foundation_ready(settings, user) else [],
        "scope": "Documented, locally supported capabilities. No provider discovery request or credit verification was made. Private preview identifiers are never returned.",
    }


@router.get("/workspaces")
def workspaces(
    request: Request,
    user=User,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
):
    with request.app.state.db.connect() as c:
        total = c.execute(
            "SELECT count(*) FROM shared_workspaces WHERE owner=?", (user["id"],)
        ).fetchone()[0]
        rows = c.execute(
            "SELECT id,name,created FROM shared_workspaces WHERE owner=? ORDER BY created DESC,id LIMIT ? OFFSET ?",
            (user["id"], limit, offset),
        ).fetchall()
        return {
            "items": [dict(r) for r in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }


@router.post("/workspaces", status_code=201)
def create_workspace(body: WorkspaceInput, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        if (
            c.execute(
                "SELECT count(*) FROM shared_workspaces WHERE owner=?", (user["id"],)
            ).fetchone()[0]
            >= 100
        ):
            raise HTTPException(409, "Workspace limit reached.")
        wid = ident()
        try:
            c.execute(
                "INSERT INTO shared_workspaces VALUES(?,?,?,?)",
                (wid, user["id"], body.name, now()),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(
                409, "A workspace with this name already exists."
            ) from None
        row = workspace(c, user["id"], wid)
        return {k: row[k] for k in ("id", "name", "created")}


@router.get("/workspaces/{wid}")
def workspace_detail(wid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        row = workspace(c, user["id"], wid)
        return {k: row[k] for k in ("id", "name", "created")}


@router.post("/assets", status_code=201)
def upload_asset(
    request: Request,
    file: Annotated[UploadFile, File()],
    workspace_id: str = Form(...),
    kind: Literal[
        "original_audio",
        "processed_audio",
        "uploaded_document",
        "transcript",
        "analysis_result",
        "export_package",
    ] = Form(...),
    rights_confirmed: bool = Form(False),
    previous: str | None = Form(None),
    user=User,
):
    if not rights_confirmed:
        raise HTTPException(400, "Confirm you may store this asset privately.")
    # Client filename is deliberately ignored. Generated audio provenance cannot be forged through upload.
    content_type = file.content_type or ""
    if content_type in ("audio/x-wav", "audio/wave"):
        content_type = "audio/wav"
    raw = file.file.read(MAX_ASSET + 1)
    with request.app.state.db.connect(write=True) as c:
        return put(
            c, user["id"], workspace_id, kind, content_type, raw, previous=previous
        )


@router.post("/assets/import-audio", status_code=201)
def import_audio(body: ImportAudio, request: Request, user=User):
    """Copy a verified owned research recording into one explicit workspace."""
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        workspace(c, uid, body.workspace_id)
        row = c.execute(
            "SELECT digest,wav,report FROM audio WHERE id=? AND owner=?",
            (body.audio_id, uid),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Recording not found.")
        raw = bytes(row["wav"])
        report = json.loads(row["report"])
        if (
            not report.get("rightsAttested")
            or digest(raw) != row["digest"]
            or report.get("checksumSha256") != row["digest"]
        ):
            raise HTTPException(409, "Recording rights or integrity not verified.")
        existing = c.execute(
            "SELECT * FROM shared_assets WHERE workspace=? AND source_ref=? AND origin='legacy_audio_import' AND checksum=?",
            (body.workspace_id, body.audio_id, row["digest"]),
        ).fetchone()
        if existing:
            return public_asset(dict(existing))
        return put(
            c,
            uid,
            body.workspace_id,
            "original_audio",
            "audio/wav",
            raw,
            origin="legacy_audio_import",
            source_ref=body.audio_id,
        )


@router.get("/assets")
def list_assets(
    request: Request,
    user=User,
    workspace_id: Id | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
):
    with request.app.state.db.connect() as c:
        if workspace_id:
            workspace(c, user["id"], workspace_id)
        args = (user["id"], workspace_id, workspace_id)
        where = "owner=? AND (? IS NULL OR workspace=?)"
        total = c.execute(
            "SELECT count(*) FROM shared_assets WHERE " + where, args
        ).fetchone()[0]
        rows = c.execute(
            "SELECT * FROM shared_assets WHERE "
            + where
            + " ORDER BY created DESC,id LIMIT ? OFFSET ?",
            (*args, limit, offset),
        ).fetchall()
        return {
            "items": [public_asset(dict(r)) for r in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }


@router.get("/assets/{aid}")
def asset_detail(aid: Id, request: Request, user=User, workspace_id: Id | None = None):
    with request.app.state.db.connect() as c:
        return public_asset(asset(c, user["id"], aid, workspace_id))


@router.get("/assets/{aid}/download")
def download_asset(
    aid: Id, request: Request, user=User, workspace_id: Id | None = None
):
    with request.app.state.db.connect() as c:
        row, raw = read(c, user["id"], aid, workspace_id)
    suffix = {"audio/wav": "wav", "application/pdf": "pdf", "application/json": "json"}[
        row["mime"]
    ]
    return Response(
        raw,
        media_type=row["mime"],
        headers={
            "Content-Disposition": f'attachment; filename="shruti-{aid}.{suffix}"',
            "X-Shruti-Asset-Sha256": row["checksum"],
            "Content-Security-Policy": "sandbox; default-src 'none'",
        },
    )


@router.post("/jobs/submit", status_code=202)
def submit(body: Submit, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        return enqueue(c, request.app.state.settings, user, body)


@router.get("/usage")
def usage(
    request: Request,
    user=User,
    workspace_id: Id | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
):
    with request.app.state.db.connect() as c:
        if workspace_id:
            workspace(c, user["id"], workspace_id)
        args = (user["id"], workspace_id, workspace_id)
        where = "owner=? AND (? IS NULL OR workspace=?)"
        summary = [
            dict(r)
            for r in c.execute(
                "SELECT operation,state,count(*) AS requests FROM shared_usage WHERE "
                + where
                + " GROUP BY operation,state",
                args,
            )
        ]
        rows = [
            dict(r)
            for r in c.execute(
                "SELECT job,workspace,operation,units_reserved,state,provider_usage,request_id,created,updated FROM shared_usage WHERE "
                + where
                + " ORDER BY created DESC,job LIMIT ? OFFSET ?",
                (*args, limit, offset),
            )
        ]
        for row in rows:
            row["provider_usage"] = (
                json.loads(row["provider_usage"]) if row["provider_usage"] else None
            )
        legacy = c.execute(
            "SELECT coalesce(sum(tts),0),coalesce(sum(asr),0) FROM provider_reservations WHERE owner=?",
            (user["id"],),
        ).fetchone()
        return {
            "legacy_account_reservations": None
            if workspace_id
            else {"tts": legacy[0], "asr": legacy[1]},
            "summary": summary,
            "items": rows,
            "scope": "Conservative request reservations and returned numeric usage, not provider billing or credit-balance verification.",
        }
