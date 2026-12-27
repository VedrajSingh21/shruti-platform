"""Owner-scoped resource detail and metadata-only export; no provider calls."""

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from .auth import require_user
from .db import digest, dumps, now
from .debugger import diagnose_pair
from .research import debugger_listening

router = APIRouter(prefix="/api/v1", tags=["evidence"])
User = Depends(require_user)


def experiment_detail(c, uid, eid):
    row = c.execute(
        "SELECT id,kind,report,input,created FROM experiments WHERE id=? AND owner=?",
        (eid, uid),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Experiment not found.")
    report = json.loads(row["report"])
    result = {
        "id": row["id"],
        "kind": row["kind"],
        "created": row["created"],
        "report": report,
        "input": json.loads(row["input"]),
    }
    if row["kind"] == "pair":
        result["debugger"] = diagnose_pair(c, uid, eid)
        result["research"] = debugger_listening(
            c, eid, result["debugger"]["pair"]["eligible_matched_outcome"]
        )
    return result


@router.get("/experiments/{eid}")
def experiment(eid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN")
        return experiment_detail(c, user["id"], eid)


def profile(pid: str, request: Request, user=User):
    # Legacy helper; new profile router handles both record types.
    with request.app.state.db.connect() as c:
        row = c.execute(
            "SELECT report FROM profiles WHERE id=? AND owner=?", (pid, user["id"])
        ).fetchone()
    if not row:
        raise HTTPException(404, "Profile not found.")
    return json.loads(row["report"])


@router.get("/experiments/{eid}/export")
def export(eid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN")
        payload = experiment_detail(c, user["id"], eid)
    doc = {
        "format": "shruti-private-experiment-v1",
        "exported_at": now(),
        "scope": "Owner-only metadata and measurements; no raw WAV bytes. Drafts and automatic screens are not human-verified speech evidence.",
        "payload": payload,
        "payload_sha256": digest(dumps(payload)),
    }
    return Response(
        dumps(doc),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="shruti-experiment-{payload["id"]}.json"'
        },
    )


@router.get("/debugger/cases/{eid}")
def debugger_case(eid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN")
        return diagnose_pair(c, user["id"], eid)


@router.get("/debugger/cases/{eid}/export")
def debugger_export(eid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN")
        payload = diagnose_pair(c, user["id"], eid)
    doc = {
        "format": "shruti-private-debugger-export-v1",
        "exported_at": now(),
        "payload": payload,
        "payload_sha256": digest(dumps(payload)),
    }
    return Response(
        dumps(doc),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="shruti-debugger-{payload["pair"]["experiment_id"]}.json"'
        },
    )
