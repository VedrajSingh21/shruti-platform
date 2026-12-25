"""Authenticated agent runs and exact, idempotent local draft approval."""

from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, HTTPException, Request

from ..auth import require_user
from ..db import digest, dumps, ident, now
from .contracts import DESCRIPTIONS, MAX_STEPS, VERSION, ApplyInput, RunInput
from .engine import Agent
from .tools import TOOLS, ToolContext

router = APIRouter(prefix="/api/v1/agent")
User = Depends(require_user)
SLOT = threading.BoundedSemaphore(2)
RUN_LIMIT = 200
REPORT_LIMIT = 512 * 1024


def owned_run(c, uid, rid):
    row = c.execute(
        "SELECT * FROM agent_runs WHERE owner=? AND id=?", (uid, rid)
    ).fetchone()
    if not row:
        raise LookupError("Agent run unavailable.")
    return row


def decode(row):
    if digest(row["result"]) != row["result_digest"]:
        raise HTTPException(409, "Agent audit digest mismatch.")
    result = json.loads(row["result"])
    return result | {
        "audit_sha256": row["result_digest"],
        "applied_experiment": row["applied_experiment"],
        "applied_at": row["applied_at"],
    }


@router.get("/tools")
def tools():
    return {
        "agent": VERSION,
        "goals": DESCRIPTIONS,
        "tools": TOOLS,
        "step_limit": MAX_STEPS,
        "default_policy": "Local reads only. One explicit, checksum-approved private draft operation is available; no live provider execution.",
    }


@router.post("/runs", status_code=201)
def run(body: RunInput, request: Request, user=User):
    db = request.app.state.db
    uid = user["id"]
    if not SLOT.acquire(False):
        raise HTTPException(409, "Research agent is busy; retry shortly.")
    try:
        with db.connect() as c:
            if (
                c.execute(
                    "SELECT count(*) FROM agent_runs WHERE owner=?", (uid,)
                ).fetchone()[0]
                >= RUN_LIMIT
            ):
                raise HTTPException(409, "Private agent run storage limit reached.")
        result = Agent(ToolContext(request, user), body).execute()
        encoded = dumps(result)
        if len(encoded.encode("utf8")) > REPORT_LIMIT:
            raise HTTPException(
                413, "Agent result exceeds the audit size cap. Choose a smaller scope."
            )
        checksum = digest(encoded)
        with db.connect(write=True) as c:
            if (
                c.execute(
                    "SELECT count(*) FROM agent_runs WHERE owner=?", (uid,)
                ).fetchone()[0]
                >= RUN_LIMIT
            ):
                raise HTTPException(409, "Private agent run storage limit reached.")
            c.execute(
                "INSERT INTO agent_runs(id,owner,goal,status,result,result_digest,created) VALUES(?,?,?,?,?,?,?)",
                (
                    result["id"],
                    uid,
                    result["goal"],
                    result["status"],
                    encoded,
                    checksum,
                    result["created"],
                ),
            )
        return result | {
            "audit_sha256": checksum,
            "applied_experiment": None,
            "applied_at": None,
        }
    finally:
        SLOT.release()


@router.get("/runs")
def runs(request: Request, user=User):
    with request.app.state.db.connect() as c:
        rows = c.execute(
            "SELECT * FROM agent_runs WHERE owner=? ORDER BY created DESC,id LIMIT 100",
            (user["id"],),
        ).fetchall()
        result = []
        for row in rows:
            r = decode(row)
            result.append(
                {
                    k: r[k]
                    for k in (
                        "id",
                        "agent",
                        "goal",
                        "status",
                        "summary",
                        "created",
                        "audit_sha256",
                        "applied_experiment",
                        "applied_at",
                    )
                }
            )
    return {
        "runs": result,
        "scope": "Private account-owned audit summaries; fetch an individual run for its evidence trace.",
    }


@router.get("/runs/{rid}")
def detail(rid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return decode(owned_run(c, user["id"], rid))


@router.post("/runs/{rid}/apply")
def apply(rid: str, body: ApplyInput, request: Request, user=User):
    db = request.app.state.db
    uid = user["id"]
    with db.connect(write=True) as c:
        row = owned_run(c, uid, rid)
        r = decode(row)
        proposal = r.get("proposal")
        if not proposal or r["status"] != "complete":
            raise HTTPException(409, "This run has no approvable draft.")
        exact = {"operation": proposal["operation"], "payload": proposal["payload"]}
        if (
            body.approval_checksum != "sha256:" + digest(dumps(exact))
            or body.approval_checksum != proposal["approval_checksum"]
        ):
            raise HTTPException(
                409, "Approval checksum does not match the exact proposed draft."
            )
        if exact["operation"] != "save_local_pair_draft":
            raise HTTPException(409, "Unsupported agent action.")
        if row["applied_experiment"]:
            return {
                "status": "already_applied",
                "experiment_id": row["applied_experiment"],
                "provider_calls": 0,
            }
        payload = exact["payload"]
        canonical = dumps(payload)
        # Reuse an identical pair rather than silently creating repeated provider work.
        existing = c.execute(
            "SELECT id FROM experiments WHERE owner=? AND kind='pair' AND input=? ORDER BY created LIMIT 1",
            (uid, canonical),
        ).fetchone()
        applied_at = now()
        if existing:
            eid = existing["id"]
            status = "reused_existing"
        else:
            if (
                c.execute(
                    "SELECT count(*) FROM experiments WHERE owner=?", (uid,)
                ).fetchone()[0]
                >= 200
            ):
                raise HTTPException(409, "Experiment storage limit reached.")
            eid = ident()
            status = "saved_draft"
            record = {
                "id": eid,
                "title": "Agent-prepared controlled speech pair draft",
                "pillar": "Voice Stress Lab",
                "model": "Sarvam’s latest TTS model",
                "voice": "Not specified",
                "language": "hi-IN",
                "datasetVersion": "Private recordings",
                "benchmarkVersion": "v1",
                "status": "Pilot",
                "verificationStatus": "Unverified",
                "timestamp": applied_at,
                "summary": "Agent-prepared draft saved after exact approval. No synthesis or provider request; independent review and explicit verified free-credit authorization required.",
                "checksum": "sha256:" + digest(canonical),
                "agent_run_id": rid,
            }
            c.execute(
                "INSERT INTO experiments VALUES(?,?,?,?,?,?)",
                (eid, uid, "pair", dumps(record), canonical, applied_at),
            )
        c.execute(
            "UPDATE agent_runs SET applied_experiment=?,applied_at=? WHERE owner=? AND id=?",
            (eid, applied_at, uid, rid),
        )
    return {
        "status": status,
        "experiment_id": eid,
        "provider_calls": 0,
        "note": "Local draft only. Use the existing independent review and provider-gated research controls for any real experiment.",
    }
