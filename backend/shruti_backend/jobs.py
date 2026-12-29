"""Durable, bounded local validation jobs. Never replay external provider calls."""
import json
import logging
import threading
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .auth import require_user
from .db import digest, dumps, ident, now
from .hub import manifest
from .foundation import jobs as shared
from .foundation.contracts import Id

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])
User = Depends(require_user)
LOG = logging.getLogger(__name__)
LEASE_SECONDS = 300
MAX_ATTEMPTS = 3


class ValidationInput(BaseModel):
    dataset_id: str = Field(min_length=1, max_length=64)
    version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")


class Confirm(BaseModel):
    confirm: Literal[True]


def serialize(row, include_result=False):
    result = {k: row[k] for k in ("id", "kind", "state", "attempts", "created", "updated", "error")}
    result["input"] = json.loads(row["payload"])
    if include_result:
        result["result"] = json.loads(row["result"]) if row["result"] else None
    return result


def get_owned(c, uid, jid):
    row = c.execute("SELECT * FROM jobs WHERE id=? AND owner=?", (jid, uid)).fetchone()
    if row is None:
        raise HTTPException(404, "Job not found.")
    return row


@router.post("/dataset-validation", status_code=202)
def enqueue(body: ValidationInput, request: Request, user=User):
    uid = user["id"]
    payload = dumps({"dataset_id": body.dataset_id, "version": body.version})
    fingerprint = digest(payload)
    with request.app.state.db.connect(write=True) as c:
        prior = c.execute("SELECT * FROM jobs WHERE owner=? AND idempotency_key=?", (uid, body.idempotency_key)).fetchone()
        if prior:
            if prior["request_hash"] != fingerprint:
                raise HTTPException(409, "Idempotency key already used for different input.")
            return serialize(prior, True)
        dataset = c.execute("SELECT version FROM datasets WHERE owner=? AND id=?", (uid, body.dataset_id)).fetchone()
        if not dataset:
            raise HTTPException(404, "Dataset not found.")
        if dataset["version"] != body.version:
            raise HTTPException(409, "Dataset changed; refresh before validating.")
        if c.execute("SELECT count(*) FROM jobs WHERE owner=?", (uid,)).fetchone()[0] >= 200:
            raise HTTPException(409, "Job history limit reached; remove completed jobs.")
        if c.execute("SELECT count(*) FROM jobs WHERE owner=? AND state IN ('queued','running')", (uid,)).fetchone()[0] >= 5:
            raise HTTPException(429, "Too many active jobs.")
        jid = ident()
        c.execute("""INSERT INTO jobs(id,owner,kind,payload,request_hash,idempotency_key,state,created,updated)
                     VALUES(?,?,'dataset_validation',?,?,?,'queued',?,?)""",
                  (jid, uid, payload, fingerprint, body.idempotency_key, now(), now()))
        return serialize(get_owned(c, uid, jid), True)


@router.get("")
def list_jobs(request: Request, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0, le=10000), user=User, workspace_id: Id | None = None, shared_jobs: bool = False):
    uid = user["id"]
    with request.app.state.db.connect() as c:
        if workspace_id or shared_jobs:
            return shared.list_jobs(c,uid,workspace_id,limit,offset)
        total = c.execute("SELECT count(*) FROM jobs WHERE owner=?", (uid,)).fetchone()[0]
        rows = c.execute("SELECT * FROM jobs WHERE owner=? ORDER BY created DESC,id LIMIT ? OFFSET ?", (uid, limit, offset)).fetchall()
    return {"items": [serialize(r) for r in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/{jid}")
def detail(jid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        row = c.execute("SELECT * FROM jobs WHERE owner=? AND id=?", (user["id"],jid)).fetchone()
        return serialize(row,True) if row else shared.view(shared.owned(c,user["id"],jid))


@router.post("/{jid}/cancel")
def cancel(jid: str, body: Confirm, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        row = c.execute("SELECT * FROM jobs WHERE owner=? AND id=?", (uid,jid)).fetchone()
        if not row:
            return shared.cancel(c,uid,jid)
        if row["state"] == "cancelled":
            return serialize(row, True)
        if row["state"] != "queued":
            raise HTTPException(409, "Only queued jobs can be cancelled.")
        c.execute("UPDATE jobs SET state='cancelled',updated=? WHERE id=? AND owner=?", (now(), jid, uid))
        return serialize(get_owned(c, uid, jid), True)


@router.post("/{jid}/delete")
def delete(jid: str, body: Confirm, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        row = get_owned(c, uid, jid)
        if row["state"] not in ("succeeded", "failed", "cancelled"):
            raise HTTPException(409, "Active jobs cannot be deleted.")
        c.execute("DELETE FROM jobs WHERE id=? AND owner=?", (jid, uid))
    return {"deleted": True}


def claim(db, clock=None):
    t = int(time.time()) if clock is None else clock
    with db.connect(write=True) as c:
        c.execute("""UPDATE jobs SET state='failed',error='attempt_limit',lease_token=NULL,lease_until=NULL,updated=?
                     WHERE state='running' AND lease_until<=? AND attempts>=?""", (now(), t, MAX_ATTEMPTS))
        row = c.execute("""SELECT * FROM jobs WHERE state='queued'
                         OR (state='running' AND lease_until<=? AND attempts<?)
                         ORDER BY created,id LIMIT 1""", (t, MAX_ATTEMPTS)).fetchone()
        if row is None:
            return None
        token = ident()
        c.execute("UPDATE jobs SET state='running',attempts=attempts+1,lease_token=?,lease_until=?,updated=? WHERE id=?",
                  (token, t + LEASE_SECONDS, now(), row["id"]))
        return dict(c.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone())


def finish(db, job, result=None, error=None):
    with db.connect(write=True) as c:
        return c.execute("""UPDATE jobs SET state=?,result=?,error=?,lease_token=NULL,lease_until=NULL,updated=?
                            WHERE id=? AND state='running' AND lease_token=?""",
                         ("failed" if error else "succeeded", dumps(result) if result is not None else None,
                          error, now(), job["id"], job["lease_token"])).rowcount == 1


def process_one(db):
    job = claim(db)
    if not job:
        return False
    try:
        data = json.loads(job["payload"])
        if job["kind"] != "dataset_validation":
            finish(db, job, error="unsupported_job")
            return True
        # Consistent WAL read snapshot, without holding a long write lock.
        with db.connect() as c:
            c.execute("BEGIN")
            report = manifest(c, job["owner"], data["dataset_id"], verify=True)
            if report["dataset"]["version"] != data["version"]:
                finish(db, job, error="dataset_version_changed")
                return True
        report["manifest_sha256"] = digest(dumps(report))
        report["valid_integrity"] = not any(i["issue"] in {
            "checksum_mismatch", "invalid_pcm", "pcm_metadata_mismatch", "duplicate_checksum"
        } for i in report["issues"])
        finish(db, job, result=report)
    except LookupError:
        finish(db, job, error="dataset_not_found")
    except Exception:
        # Log only generic job metadata, no private input, audio or exception content.
        LOG.error("Local validation job failed: %s", job["id"])
        finish(db, job, error="validation_failed")
    return True


class Worker:
    def __init__(self, db, *, onboarding_cleanup=False):
        self.db = db
        self.onboarding_cleanup = onboarding_cleanup
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, name="shruti-local-jobs", daemon=True)

    def run(self):
        next_cleanup = time.monotonic() + 3600
        while not self.stop.is_set():
            try:
                if self.onboarding_cleanup and time.monotonic() >= next_cleanup:
                    from .preview_onboarding import cleanup
                    cleanup(self.db)
                    next_cleanup = time.monotonic() + 3600
                if process_one(self.db):
                    continue
            except Exception:
                LOG.error("Local job dispatcher failed; retrying poll")
            self.stop.wait(5 if getattr(self.db, "backend", "") == "postgresql" else 0.5)

    def start(self):
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=5)
