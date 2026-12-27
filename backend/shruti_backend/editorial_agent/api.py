"""Authenticated sessions with exact approvals and a non-autonomous proposal importer."""

from __future__ import annotations

import json
import re
import threading

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError

from ..auth import require_user
from ..config import foundation_ready
from ..db import digest, dumps, ident, now
from ..foundation import jobs
from ..foundation.assets import read
from ..foundation.contracts import Id
from . import contracts as C
from . import service as S

router = APIRouter(prefix="/api/v1/agent", tags=["Editorial assistant"])
User = Depends(require_user)
CAPACITY = threading.BoundedSemaphore(2)


def db(request):
    return request.app.state.db


def clean(c, uid, oid):
    row = c.execute(
        "SELECT * FROM editorial_agent_operations WHERE id=? AND owner=?", (oid, uid)
    ).fetchone()
    if not row:
        S.fail(404, "Agent operation not found.")
    s = S.session(c, uid, row["session"])
    if digest(row["proposal"]) != row["checksum"]:
        S.fail(409, "Stored agent proposal integrity mismatch.")
    if row["output"] and digest(row["output"]) != row["output_checksum"]:
        S.fail(409, "Stored agent result integrity mismatch.")
    return s, dict(row)


def operation(c, row):
    if digest(row["proposal"]) != row["checksum"] or (
        row["output"] and digest(row["output"]) != row["output_checksum"]
    ):
        S.fail(409, "Stored agent audit integrity mismatch.")
    out = json.loads(row["output"]) if row["output"] else None
    p = json.loads(row["proposal"])
    states = []
    if out:
        for jid in out.get("job_ids", []):
            r = c.execute(
                "SELECT id,status,error_code,outcome_unknown,output_ref FROM shared_jobs WHERE id=? AND owner=? AND workspace=?",
                (jid, row["owner"], p["scope"]["workspace_id"]),
            ).fetchone()
            if r:
                states.append(dict(r))
    cancellations = []
    for event in c.execute(
        "SELECT * FROM editorial_agent_cancellations WHERE operation=? AND owner=? ORDER BY created,id",
        (row["id"], row["owner"]),
    ):
        if digest(event["result"]) != event["checksum"]:
            S.fail(409, "Cancellation evidence integrity mismatch.")
        cancellations.append(
            {
                "job_id": event["job"],
                "result": json.loads(event["result"]),
                "created": event["created"],
            }
        )
    return {
        "id": row["id"],
        "message_id": row["message"],
        "tool": row["tool"],
        "proposal": p,
        "cancellations": cancellations,
        "approval_checksum": row["checksum"],
        "status": row["status"],
        "approval": json.loads(row["approval"]) if row["approval"] else None,
        "output": out,
        "jobs": states,
        "error": row["error"],
        "created": row["created"],
        "updated": row["updated"],
        "interruption_policy": "An operation left running after interruption is not replayed. Check its linked service and job history before any new approval.",
    }


def add_plan(c, request, user, s, mid, call, instruction):
    if (
        c.execute(
            "SELECT count(*) FROM editorial_agent_operations WHERE session=?",
            (s["id"],),
        ).fetchone()[0]
        >= S.OP_LIMIT
    ):
        S.fail(409, "Session operation limit reached.")
    p = S.prepare(c, request.app.state.settings, user, s, call, instruction)
    oid = ident()
    p["operation_id"] = oid
    raw = dumps(p)
    if len(raw.encode()) > S.OUTPUT_LIMIT:
        S.fail(413, "Plan exceeds size limit.")
    ts = now()
    c.execute(
        "INSERT INTO editorial_agent_operations(id,session,owner,message,tool,proposal,checksum,status,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            oid,
            s["id"],
            user["id"],
            mid,
            call.tool,
            raw,
            digest(raw),
            "awaiting_approval",
            ts,
            ts,
        ),
    )
    return operation(c, clean(c, user["id"], oid)[1])


def local_calls(s, text):
    """Conservative routing of common requests. No guessed resources, settings or facts."""
    low = text.lower()
    if "release" in low and s["story"]:
        return [C.Call(tool="create_release_draft")]
    if "claim" in low and s["story"]:
        return [C.Call(tool="extract_claims")]
    if s["story"] and ("translate" in low or "multilingual" in low):
        locales = re.findall(r"\b[a-z]{2}-IN\b", text)
        if locales:
            return [
                C.Call(
                    tool="translate_script",
                    arguments={"languages": list(dict.fromkeys(locales))[:4]},
                )
            ]
        return [C.Call(tool="get_story")]
    if "dataset" in low:
        return [C.Call(tool="find_datasets")]
    if "find" in low and ("audio" in low or "recording" in low):
        return [C.Call(tool="find_audio_assets")]
    if s["story"]:
        return [C.Call(tool="get_story")]
    return [C.Call(tool="find_audio_assets"), C.Call(tool="find_datasets")]


@router.get("/editorial-tools")
def catalog(request: Request, user=User):
    return {
        "tools": C.catalogs(),
        "native_model_function_calls": False,
        "model_planning": "Sarvam 105B JSON tool proposals, strict validation and separate human approvals.",
        "live_enabled_for_account": foundation_ready(request.app.state.settings, user),
    }


@router.post("/sessions", status_code=201)
def create(body: C.OpenSession, request: Request, user=User):
    with db(request).connect(write=True) as c:
        return S.create(c, user["id"], body)


@router.get("/sessions")
def sessions(request: Request, user=User):
    with db(request).connect() as c:
        rows = []
        for r in c.execute(
            "SELECT id FROM editorial_agent_sessions WHERE owner=? ORDER BY updated DESC,id LIMIT 100",
            (user["id"],),
        ):
            try:
                rows.append(S.session(c, user["id"], r["id"]))
            except HTTPException:
                continue
        return {"items": rows}


@router.get("/sessions/{sid}")
def detail(sid: Id, request: Request, user=User):
    with db(request).connect() as c:
        s = S.session(c, user["id"], sid)
        return {
            **s,
            "messages": [
                dict(r)
                for r in c.execute(
                    "SELECT id,instruction,created FROM editorial_agent_messages WHERE session=? ORDER BY created,id LIMIT 200",
                    (sid,),
                )
            ],
            "operations": [
                operation(c, r)
                for r in c.execute(
                    "SELECT * FROM editorial_agent_operations WHERE session=? AND owner=? ORDER BY created,id LIMIT 200",
                    (sid, user["id"]),
                )
            ],
        }


@router.get("/sessions/{sid}/operations")
def operations(sid: Id, request: Request, user=User):
    return {"items": detail(sid, request, user)["operations"]}


@router.post("/sessions/{sid}/messages", status_code=201)
def message(sid: Id, body: C.Message, request: Request, user=User):
    settings = request.app.state.settings
    serialized = dumps(body.model_dump(mode="json"))
    if len(serialized.encode()) > 128 * 1024:
        S.fail(413, "Agent instruction or tool arguments exceed size limit.")
    if any(secret in serialized for secret in jobs.private_values(settings)):
        S.fail(422, "Remove server credentials or private configuration before saving.")
    with db(request).connect(write=True) as c:
        s = S.session(c, user["id"], sid)
        if (
            c.execute(
                "SELECT count(*) FROM editorial_agent_messages WHERE session=?", (sid,)
            ).fetchone()[0]
            >= 200
        ):
            S.fail(409, "Session message limit reached.")
        mid = ident()
        c.execute(
            "INSERT INTO editorial_agent_messages VALUES(?,?,?,?,?)",
            (mid, sid, user["id"], body.instruction, now()),
        )
        calls = (
            [C.Call(tool="plan_with_sarvam")]
            if body.planner == "sarvam"
            else (body.calls or local_calls(s, body.instruction))
        )
        # Each op planned separately; if one is invalid, the entire draft rolls back.
        ops = [
            add_plan(c, request, user, s, mid, call, body.instruction) for call in calls
        ]
        c.execute(
            "UPDATE editorial_agent_sessions SET updated=? WHERE id=?", (now(), sid)
        )
        return {
            "message_id": mid,
            "operations": ops,
            "note": "Review and approve the exact proposal(s). No provider work dispatched by message creation.",
        }


@router.post("/operations/{oid}/approve")
def approve(oid: Id, body: C.Approve, request: Request, user=User):
    uid = user["id"]
    if not CAPACITY.acquire(False):
        S.fail(429, "Agent execution busy. Retry after current operation finishes.")
    try:
        with db(request).connect(write=True) as c:
            s, r = clean(c, uid, oid)
            if body.approval_checksum != r["checksum"]:
                S.fail(409, "Approval does not match exact proposal.")
            if r["status"] != "awaiting_approval":
                return operation(c, r)
            p = json.loads(r["proposal"])
            if p["provider_requests"] and not (
                body.permits_provider_processing
                and body.confirms_free_credits_and_no_billing
            ):
                S.fail(
                    422,
                    "Confirm provider data processing and verified free credits/no billing first.",
                )
            instruction = c.execute(
                "SELECT instruction FROM editorial_agent_messages WHERE id=?",
                (r["message"],),
            ).fetchone()[0]
            check = S.prepare(
                c,
                request.app.state.settings,
                user,
                s,
                C.Call(tool=p["tool"], arguments=p["arguments"]),
                instruction,
            )
            check["operation_id"] = oid
            if dumps(check) != r["proposal"]:
                S.fail(
                    409, "Resource or operation plan changed; create a new proposal."
                )
            if p["provider_requests"] and (
                not foundation_ready(request.app.state.settings, user)
                or jobs.reserved_calls(c) + p["provider_requests"]
                > request.app.state.settings.foundation_call_cap
            ):
                S.fail(
                    409,
                    "Provider not ready or local reservation cap insufficient. No provider call made.",
                )
            approval = dumps(body.model_dump(mode="json") | {"at": now()})
            c.execute(
                "UPDATE editorial_agent_operations SET status='running',approval=?,updated=? WHERE id=?",
                (approval, now(), oid),
            )
        try:
            output = S.execute(request, user, s, p, oid, instruction)
            encoded = dumps(output)
            if any(
                secret in encoded
                for secret in jobs.private_values(request.app.state.settings)
            ):
                raise HTTPException(
                    409, "Private configuration detected in result; content withheld."
                )
            if len(encoded.encode()) > S.OUTPUT_LIMIT:
                # Preserve identifiers and job references even when verbose evidence would exceed audit size.
                output = {
                    "evidence_kind": output.get("evidence_kind"),
                    "status": output.get("status"),
                    "job_ids": output.get("job_ids", []),
                    "artifacts": output.get("artifacts", []),
                    "data": {
                        "note": "Result exceeded audit size cap; open the stored resource."
                    },
                }
                encoded = dumps(output)
            status, error = "completed", None
        except (HTTPException, ValueError, ValidationError) as exc:
            # No raw exception bodies or model responses in the persisted audit.
            status, error, encoded = (
                "failed",
                f"Tool rejected or failed ({getattr(exc, 'status_code', 422)}). Open source tool for details; do not automatically retry.",
                None,
            )
        except Exception:  # noqa: BLE001 - preserve an audit even on unexpected tool failure; no raw details.
            status, error, encoded = (
                "failed",
                "Unexpected execution failure; check service histories before any retry.",
                None,
            )
        with db(request).connect(write=True) as c:
            c.execute(
                "UPDATE editorial_agent_operations SET status=?,output=?,output_checksum=?,error=?,updated=? WHERE id=? AND owner=? AND status='running'",
                (
                    status,
                    encoded,
                    digest(encoded) if encoded else None,
                    error,
                    now(),
                    oid,
                    uid,
                ),
            )
            return operation(c, clean(c, uid, oid)[1])
    finally:
        CAPACITY.release()


@router.post("/operations/{oid}/cancel")
def cancel(oid: Id, body: C.Cancel, request: Request, user=User):
    with db(request).connect(write=True) as c:
        s, r = clean(c, user["id"], oid)
        if body.job_id:
            if not body.confirms_cancel_exact_linked_job or not r["output"]:
                S.fail(422, "Confirm cancellation of this exact linked owned job.")
            output = json.loads(r["output"])
            if body.job_id not in output.get("job_ids", []):
                S.fail(404, "Job is not linked to this operation.")
            S.scoped(c, s, "shared_jobs", body.job_id)
            result = jobs.cancel(c, user["id"], body.job_id)
            payload = dumps(
                {
                    "job_id": body.job_id,
                    "status": result["status"],
                    "outcome_unknown": result["outcome_unknown"],
                }
            )
            c.execute(
                "INSERT INTO editorial_agent_cancellations VALUES(?,?,?,?,?,?,?)",
                (
                    ident(),
                    oid,
                    body.job_id,
                    user["id"],
                    payload,
                    digest(payload),
                    now(),
                ),
            )
            return operation(c, clean(c, user["id"], oid)[1])
        if r["status"] == "awaiting_approval":
            c.execute(
                "UPDATE editorial_agent_operations SET status='cancelled',updated=? WHERE id=?",
                (now(), oid),
            )
        elif r["status"] == "running":
            S.fail(
                409,
                "Operation execution is in progress or interrupted; use exact linked service jobs instead of replaying.",
            )
        else:
            # The underlying job may be deduplicated/shared with other operations.
            # Never silently cancel a shared provider job from this generic agent view.
            S.fail(
                409,
                "Completed operation audit retained. Cancel queued provider jobs in their own workspace tool.",
            )
        return operation(c, clean(c, user["id"], oid)[1])


@router.post("/operations/{oid}/materialize-plan")
def materialize_plan(oid: Id, request: Request, user=User):
    uid = user["id"]
    with db(request).connect(write=True) as c:
        s, r = clean(c, uid, oid)
        if (
            r["tool"] != "plan_with_sarvam"
            or r["status"] != "completed"
            or not r["output"]
        ):
            S.fail(409, "No approved Sarvam planning job exists.")
        output = json.loads(r["output"])
        jid = output["data"]["job_id"]
        jr = S.scoped(c, s, "shared_jobs", jid)
        if jr["status"] != "completed" or not jr["output_ref"]:
            S.fail(409, "Sarvam planning job has not completed.")
        _, raw = read(c, uid, jr["output_ref"], s["workspace"])
        try:
            content = json.loads(raw)["text"]
            parsed = json.loads(content)
            if (
                set(parsed) != {"calls"}
                or not isinstance(parsed["calls"], list)
                or not 1 <= len(parsed["calls"]) <= 5
            ):
                raise ValueError()
            calls = [C.Call.model_validate(x) for x in parsed["calls"]]
            if any(x.tool == "plan_with_sarvam" for x in calls):
                raise ValueError()
        except (ValueError, TypeError, KeyError, ValidationError):
            S.fail(
                422,
                "Model did not return a bounded valid tool-call list. No operation imported.",
            )
        marker = "Validated provider plan " + oid
        prior = c.execute(
            "SELECT id FROM editorial_agent_messages WHERE session=? AND instruction=?",
            (s["id"], marker),
        ).fetchone()
        if prior:
            return {
                "message_id": prior[0],
                "operations": [
                    operation(c, q)
                    for q in c.execute(
                        "SELECT * FROM editorial_agent_operations WHERE message=? ORDER BY created,id",
                        (prior[0],),
                    )
                ],
            }
        mid = ident()
        c.execute(
            "INSERT INTO editorial_agent_messages VALUES(?,?,?,?,?)",
            (mid, s["id"], uid, marker, now()),
        )
        return {
            "message_id": mid,
            "operations": [
                add_plan(c, request, user, s, mid, x, marker) for x in calls
            ],
            "note": "Model proposals are untrusted and require independent exact approval; no tool executed.",
        }
