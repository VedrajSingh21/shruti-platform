"""Authenticated actual edit previews, commits and immutable restoration."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from ..auth import require_user
from ..foundation.contracts import Id
from . import service
from .contracts import Edit, Restore

router = APIRouter(prefix="/api/v1/audio", tags=["audio refinement"])
User = Depends(require_user)


@router.post("/edit/preview")
def preview(body: Edit, request: Request, user=User):
    with (
        service.capacity(),
        tempfile.TemporaryDirectory(prefix="shruti-preview-") as folder,
    ):
        _, files, details = service.prepare(
            request.app.state.db,
            request.app.state.settings,
            user["id"],
            body,
            Path(folder),
        )
        if body.preview_part >= len(files):
            raise HTTPException(422, "Preview part unavailable.")
        item = files[body.preview_part]
        measured = details["output_measurements"][body.preview_part]
        return Response(
            item["path"].read_bytes(),
            media_type="audio/wav",
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Shruti-Preview-Checksum": item["checksum"],
                "X-Shruti-Preview-Duration-Ms": str(item["duration_ms"]),
                "X-Shruti-Preview-Sample-Rate": str(details["sample_rate"]),
                "X-Shruti-Preview-Parts": str(len(files)),
                "X-Shruti-Preview-Rms-Dbfs": str(measured["rms_dbfs"]),
                "X-Shruti-Preview-Peak-Dbfs": str(measured["peak_dbfs"]),
                "X-Shruti-Preview-Full-Scale-Samples": str(
                    measured["full_scale_samples"]
                ),
            },
        )


@router.post("/edit", status_code=201)
def commit(body: Edit, request: Request, user=User):
    return service.commit(
        request.app.state.db, request.app.state.settings, user["id"], body
    )


@router.get("/{aid}/versions")
def versions(aid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return service.versions(c, user["id"], aid)


@router.get("/{aid}/edit-history")
def history(aid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return service.history(c, user["id"], aid)


@router.get("/{aid}/edit-history/export")
def export(aid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        data = service.history(c, user["id"], aid)
    return JSONResponse(
        data,
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="shruti-edits-{aid}.json"',
        },
    )


@router.post("/{aid}/restore", status_code=201)
def restore(aid: Id, body: Restore, request: Request, user=User):
    return service.restore(
        request.app.state.db, request.app.state.settings, user["id"], aid, body
    )
