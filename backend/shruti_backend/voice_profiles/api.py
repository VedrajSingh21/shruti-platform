"""Reference profile API; existing legacy profile list remains unaffected."""

import json

from fastapi import APIRouter, Depends, HTTPException, Request

from ..auth import require_user
from ..db import now
from . import contracts as C
from . import service as S

router = APIRouter(prefix="/api/v1/profiles", tags=["voice reference profiles"])
User = Depends(require_user)


@router.get("/reference")
def list_reference(request: Request, user=User):
    with request.app.state.db.connect() as c:
        return S.list_profiles(c, user["id"])


@router.post("/reference", status_code=201)
def create_reference(body: C.Create, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        return S.create_profile(c, user["id"], body)


@router.get("/reference/models")
def models(request: Request, user=User):
    return {"models": S.supported_models(request.app.state.settings)}


@router.get("/{pid}")
def reference_profile_detail(pid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        if c.execute(
            "SELECT 1 FROM voice_reference_profiles WHERE id=? AND owner=?",
            (pid, user["id"]),
        ).fetchone():
            return S.detail(c, user["id"], pid)
        legacy = c.execute(
            "SELECT report FROM profiles WHERE id=? AND owner=?", (pid, user["id"])
        ).fetchone()
        if legacy:
            return json.loads(legacy["report"])
        raise HTTPException(404, "Profile not found.")


@router.patch("/{pid}")
def update(pid: str, body: C.Edit, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        row = S.owned(c, user["id"], pid)
        if row["version"] != body.expected_version:
            raise HTTPException(409, "Profile changed; refresh and try again.")
        c.execute(
            "UPDATE voice_reference_profiles SET name=?,language=?,speaker_description=?,purpose=? WHERE id=? AND owner=?",
            (
                body.name,
                body.language,
                body.speaker_description,
                body.purpose,
                pid,
                user["id"],
            ),
        )
        S.bump(c, user["id"], pid)
        return S.detail(c, user["id"], pid)


@router.post("/{pid}/references", status_code=201)
def attach(pid: str, body: C.Reference, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        return S.attach(c, user["id"], pid, body)


@router.post("/{pid}/references/{rid}/revoke")
def revoke(pid: str, rid: str, body: C.Revoke, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        S.owned(c, user["id"], pid)
        changed = c.execute(
            "UPDATE voice_profile_references SET revoked_at=?,revoke_reason=? WHERE id=? AND profile_id=? AND owner=? AND revoked_at IS NULL",
            (now(), body.reason, rid, pid, user["id"]),
        ).rowcount
        if not changed:
            raise HTTPException(404, "Active reference not found.")
        S.bump(c, user["id"], pid)
        return S.detail(c, user["id"], pid)


@router.post("/{pid}/analyze", status_code=201)
def analyze(pid: str, request: Request, user=User):
    return S.analyze(request.app.state.db, request.app.state.settings, user["id"], pid)


@router.post("/{pid}/compare", status_code=201)
def compare(pid: str, body: C.Compare, request: Request, user=User):
    return S.compare(
        request.app.state.db, request.app.state.settings, user["id"], pid, body
    )


@router.post("/{pid}/presets", status_code=201)
def preset(pid: str, body: C.Preset, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        return S.save_preset(c, request.app.state.settings, user["id"], pid, body)


@router.get("/{pid}/presets/{preset_id}")
def get_preset(pid: str, preset_id: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return S.preset_for(c, user["id"], pid, preset_id)


@router.delete("/{pid}")
def archive(pid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        S.owned(c, user["id"], pid)
        c.execute(
            "UPDATE voice_reference_profiles SET archived=1 WHERE id=? AND owner=?",
            (pid, user["id"]),
        )
        S.bump(c, user["id"], pid)
    return {"archived": True, "retains_private_audit": True}


@router.get("/{pid}/versions/{revision}")
def version_history(pid: str, revision: int, request: Request, user=User):
    with request.app.state.db.connect() as c:
        S.owned(c, user["id"], pid)
        row = c.execute(
            "SELECT * FROM voice_profile_versions WHERE profile_id=? AND version=?",
            (pid, revision),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Profile version not found.")
        payload = S.checked(row)
        return {
            "version": revision,
            "checksum": row["checksum"],
            "created_at": row["created_at"],
            "name": payload["name"],
            "language": payload["language"],
            "purpose": payload["purpose"],
            "reference_count": len(
                [r for r in payload["references"] if not r["revoked_at"]]
            ),
            "note": "Historical metadata only. Use current authorized references for playback and comparisons.",
        }
