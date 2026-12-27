"""Authenticated audio library API with real ingestion and byte range seeking."""

from __future__ import annotations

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
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..auth import require_user
from ..db import dumps, ident, now
from ..foundation.assets import workspace
from ..foundation.contracts import Id
from ..newsroom.service import access
from . import bridges, store
from .media import available

router = APIRouter(prefix="/api/v1/audio", tags=["audio library"])
User = Depends(require_user)
Source = Literal["uploaded", "human_reference", "ai_generated"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Metadata(Strict):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    tags: list[Annotated[str, Field(min_length=1, max_length=32)]] | None = Field(
        default=None, max_length=20
    )
    collection: Id | None = None


class Collection(Strict):
    workspace_id: Id
    name: str = Field(min_length=1, max_length=100)


class Attach(Strict):
    kind: Literal["story", "experiment"]
    target_id: Id
    confirm_share: bool = False


class Inspect(Strict):
    language: str = Field(default="und", min_length=1, max_length=32)
    transcript: str = Field(default="", max_length=5000)
    dataset_id: Id | None = None


class Import(Strict):
    workspace_id: Id
    source: Literal["legacy", "provider"]
    reference: Id
    rights_confirmed: Literal[True]


class Trim(Strict):
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    confirm: Literal[True]


def get_db(request):
    return request.app.state.db


@router.get("/capabilities")
def capability(request: Request, user=User):
    settings = request.app.state.settings
    return {
        "decoder_ready": available(settings),
        "max_upload_bytes": settings.audio_upload_mib * 1024 * 1024,
        "max_duration_seconds": settings.audio_max_seconds,
        "max_batch_files": store.MAX_FILES,
        "formats": ["WAV", "MP3", "FLAC", "AAC", "M4A", "OGG", "WebM", "MP4", "MOV"],
        "analysis_sample_rate": 16000,
        "scope": "Private stored media; no sample recordings or automatic provider request.",
    }


def upload_many(request, uid, wid, files, rights, declared, source_type):
    if not rights:
        raise HTTPException(
            422, "Confirm recording rights and private storage consent."
        )
    if not 1 <= len(files) <= store.MAX_FILES:
        raise HTTPException(422, "Choose 1–10 media files.")
    db = get_db(request)
    with db.connect() as c:
        workspace(c, uid, wid)
    items = []
    errors = []
    for f in files:
        try:
            items.append(
                store.ingest(
                    db,
                    request.app.state.settings,
                    uid,
                    wid,
                    f.file,
                    f.filename,
                    source_type=source_type,
                    declared_source=declared,
                )
            )
        except HTTPException as e:
            if len(files) == 1:
                raise
            errors.append(
                {
                    "filename": store.safe_name(f.filename),
                    "status": e.status_code,
                    "detail": e.detail,
                }
            )
        finally:
            f.file.close()
    if not items:
        statuses = {e["status"] for e in errors}
        status = next(iter(statuses)) if len(statuses) == 1 else 422
        detail = "No recording was accepted. " + "; ".join(
            e["filename"] + ": " + e["detail"] for e in errors
        )
        return JSONResponse(
            status_code=status,
            content={
                "detail": detail,
                "items": [],
                "errors": errors,
                "error": {
                    "code": "audio_batch_failed",
                    "status": status,
                    "request_id": getattr(request.state, "request_id", None),
                },
            },
        )
    return {"items": items, "errors": errors}


@router.post("/upload", status_code=201)
def upload(
    request: Request,
    workspace_id: Annotated[str, Form()],
    user=User,
    files: Annotated[list[UploadFile] | None, File()] = None,
    file: Annotated[UploadFile | None, File()] = None,
    rights_confirmed: Annotated[bool, Form()] = False,
    declared_source: Annotated[Source, Form()] = "uploaded",
):
    batch = (files or []) + ([file] if file else [])
    return upload_many(
        request,
        user["id"],
        workspace_id,
        batch,
        rights_confirmed,
        declared_source,
        "upload",
    )


@router.post("/recordings", status_code=201)
def recording(
    request: Request,
    workspace_id: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    user=User,
    rights_confirmed: Annotated[bool, Form()] = False,
    declared_source: Annotated[Source, Form()] = "uploaded",
):
    # Recording bytes come from MediaRecorder. Server cannot independently attest that device origin.
    return upload_many(
        request,
        user["id"],
        workspace_id,
        [file],
        rights_confirmed,
        declared_source,
        "microphone",
    )


@router.post("/import", status_code=201)
def import_audio(body: Import, request: Request, user=User):
    return bridges.import_recording(
        get_db(request),
        request.app.state.settings,
        user["id"],
        body.workspace_id,
        body.source,
        body.reference,
    )


@router.get("/collections")
def collections(request: Request, user=User, workspace_id: Id | None = None):
    with get_db(request).connect() as c:
        if workspace_id:
            workspace(c, user["id"], workspace_id)
        return {
            "items": [
                dict(r)
                for r in c.execute(
                    "SELECT id,workspace,name,created FROM library_collections WHERE owner=? AND (? IS NULL OR workspace=?) ORDER BY name",
                    (user["id"], workspace_id, workspace_id),
                )
            ]
        }


@router.post("/collections", status_code=201)
def create_collection(body: Collection, request: Request, user=User):
    with get_db(request).connect(write=True) as c:
        workspace(c, user["id"], body.workspace_id)
        if (
            c.execute(
                "SELECT count(*) FROM library_collections WHERE owner=?", (user["id"],)
            ).fetchone()[0]
            >= 200
        ):
            raise HTTPException(409, "Collection limit reached.")
        cid = ident()
        try:
            c.execute(
                "INSERT INTO library_collections VALUES(?,?,?,?,?)",
                (cid, body.workspace_id, user["id"], body.name, now()),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Collection name already exists.") from None
        return {"id": cid, "name": body.name, "workspace": body.workspace_id}


@router.get("/links")
def attached(
    request: Request, kind: Literal["story", "experiment"], target_id: Id, user=User
):
    with get_db(request).connect() as c:
        if kind == "story":
            access(c, user["id"], target_id)
        elif not c.execute(
            "SELECT 1 FROM experiments WHERE id=? AND owner=?", (target_id, user["id"])
        ).fetchone():
            raise HTTPException(404, "Experiment not found.")
        rows = c.execute(
            "SELECT a.* FROM library_audio a JOIN library_links l ON l.asset=a.id WHERE a.owner=? AND l.kind=? AND l.target=? ORDER BY l.created,a.id",
            (user["id"], kind, target_id),
        )
        return {"items": [store.view(c, dict(r)) for r in rows]}


@router.get("")
def listing(
    request: Request,
    user=User,
    workspace_id: Id | None = None,
    q: str = Query("", max_length=200),
    source_type: Literal[
        "upload", "microphone", "provider_generated", "processed", "legacy_import"
    ]
    | None = None,
    tag: str | None = Query(None, max_length=32),
    collection: Id | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
):
    with get_db(request).connect() as c:
        return store.list_assets(
            c, user["id"], workspace_id, q, source_type, tag, collection, limit, offset
        )


@router.get("/{aid}")
def detail(aid: Id, request: Request, user=User, workspace_id: Id | None = None):
    with get_db(request).connect() as c:
        return store.view(c, store.owned(c, user["id"], aid, workspace_id), True)


@router.head("/{aid}/stream", include_in_schema=False)
@router.get("/{aid}/stream")
def stream(aid: Id, request: Request, user=User, original: bool = False):
    return store.streaming(
        get_db(request),
        user["id"],
        aid,
        request.headers.get("range"),
        original=original,
        head=request.method == "HEAD",
        if_range=request.headers.get("if-range"),
    )


@router.head("/{aid}/download", include_in_schema=False)
@router.get("/{aid}/download")
def download(aid: Id, request: Request, user=User):
    return store.streaming(
        get_db(request),
        user["id"],
        aid,
        request.headers.get("range"),
        original=True,
        head=request.method == "HEAD",
        attachment=True,
        if_range=request.headers.get("if-range"),
    )


@router.get("/{aid}/waveform")
def peaks(aid: Id, request: Request, user=User):
    import json

    with get_db(request).connect() as c:
        row = store.owned(c, user["id"], aid)
        store.verify_version(c, row, original=False)
        return {
            "asset_id": aid,
            "duration_ms": row["duration_ms"],
            "analysis_checksum": row["analysis_checksum"],
            "peaks": json.loads(row["waveform"]),
        }


@router.patch("/{aid}")
def metadata(aid: Id, body: Metadata, request: Request, user=User):
    with get_db(request).connect(write=True) as c:
        row = store.owned(c, user["id"], aid)
        changes = body.model_dump(exclude_unset=True)
        if "collection" in changes:
            store.get_collection(c, user["id"], row["workspace"], changes["collection"])
        if "tags" in changes:
            if changes["tags"] is None:
                raise HTTPException(422, "Tags must be a list.")
            changes["tags"] = dumps(list(dict.fromkeys(changes["tags"])))
        if any(
            changes.get(k) is None
            for k in ("display_name", "description")
            if k in changes
        ):
            raise HTTPException(422, "Name and description cannot be null.")
        for key, value in changes.items():
            c.execute(
                f"UPDATE library_audio SET {key}=?,updated=? WHERE id=? AND owner=?",
                (value, now(), aid, user["id"]),
            )
        return store.view(c, store.owned(c, user["id"], aid), True)


@router.delete("/{aid}")
def delete(aid: Id, request: Request, user=User, confirm: bool = Query(False)):
    if not confirm:
        raise HTTPException(422, "Confirm deletion of this exact unreferenced version.")
    with get_db(request).connect(write=True) as c:
        return store.delete(c, user["id"], aid)


@router.post("/{aid}/attach")
def attach(aid: Id, body: Attach, request: Request, user=User):
    with get_db(request).connect(write=True) as c:
        return bridges.attach(
            c, user["id"], aid, body.kind, body.target_id, body.confirm_share
        )


@router.post("/{aid}/detach")
def detach(aid: Id, body: Attach, request: Request, user=User):
    with get_db(request).connect(write=True) as c:
        row = store.owned(c, user["id"], aid)
        c.execute(
            "DELETE FROM library_links WHERE asset=? AND kind=? AND target=? AND owner=?",
            (aid, body.kind, body.target_id, user["id"]),
        )
        return store.view(c, row, True)


@router.post("/{aid}/inspect")
def inspect(aid: Id, body: Inspect, request: Request, user=User):
    return bridges.inspect(
        get_db(request),
        user["id"],
        aid,
        body.language,
        body.transcript,
        body.dataset_id,
    )


@router.post("/{aid}/shared")
def shared(aid: Id, request: Request, user=User):
    return bridges.shared_copy(get_db(request), user["id"], aid)


@router.post("/{aid}/trim", status_code=201)
def trim(aid: Id, body: Trim, request: Request, user=User):
    return store.create_trim(
        get_db(request),
        request.app.state.settings,
        user["id"],
        aid,
        body.start_ms,
        body.end_ms,
    )
