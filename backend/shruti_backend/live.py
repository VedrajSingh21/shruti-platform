"""Explicit, owner-only research jobs; reserve before execution, never retry automatically."""

import json
import threading
from dataclasses import asdict
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .audio import measure, store_audio
from .auth import require_user
from .config import live_owner_matches
from .db import digest, dumps, ident, now
from .models import RunSettings
from .normalize import screen
from .provider import ProviderError, Sarvam
from .research import assertions, owned_pair, record_run, run_rows, status_for_runs

router = APIRouter(prefix="/api/v1/tts")
User = Depends(require_user)
JOB_LOCK = threading.Lock()
ACTIVE_JOBS = set()


class Execute(BaseModel):
    experiment_id: str
    exact_checksum: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    independent_reviewer: str = Field(min_length=2, max_length=100)
    independent_review_confirmed: Literal[True]
    free_credit_confirmed: Literal[True]
    fictional_only: Literal[True]


def receipt_meta(receipt):
    value = asdict(receipt)
    # Only known response metadata. Warning text and arbitrary usage structures
    # may expose private model labels; do not export them from the provider.
    return {
        "request_id": value["request_id"],
        "latency_ms": value["latency_ms"],
        "warning_count": len(value["warnings"]),
    }


def perform(db, uid, eid, pair, rows, key, settings):
    service = None
    current = None
    error = None
    try:
        service = Sarvam(key)
        rules = assertions(pair)
        for run in rows:
            current = run["id"]
            role = run["role"]
            record_run(db, current, "tts_started")
            wav, receipt = service.synthesize(pair[role], settings)
            analysis, measurement = measure(
                wav,
                role + " • controlled synthesis",
                "hi-IN",
                "",
                "ai_generated",
                wait=True,
            )
            store_audio(
                db,
                uid,
                wav,
                analysis,
                measurement,
                run_id=current,
                tts_receipt=receipt_meta(receipt),
            )
            record_run(db, current, "asr_started")
            transcript, meta = service.transcribe(wav)
            screened = (
                screen(transcript, rules).model_dump(mode="json") if rules else None
            )
            # Update transcript and completed run atomically.
            with db.connect(write=True) as c:
                analysis["transcript"] = transcript
                c.execute(
                    "UPDATE audio SET report=? WHERE id=? AND owner=?",
                    (dumps(analysis), analysis["id"], uid),
                )
                c.execute(
                    "UPDATE research_runs SET stage='complete',transcript=?,asr_receipt=?,automated_screen=?,updated=? WHERE id=? AND owner=?",
                    (
                        transcript,
                        dumps(receipt_meta(meta)),
                        dumps(screened) if screened is not None else None,
                        now(),
                        current,
                        uid,
                    ),
                )
            current = None
    except (ProviderError, ValueError, OSError) as e:
        error = (
            f"{e.stage}:{e.kind}"
            if isinstance(e, ProviderError)
            else "local_analysis_or_storage_failed"
        )
        if current:
            record_run(db, current, "failed", failure=error)
    except Exception:
        # A reserved job must never auto-retry or leak raw provider/secret exceptions.
        error = "execution_interrupted"
        if current:
            record_run(db, current, "failed", failure=error)
    finally:
        if service is not None:
            try:
                service.close()
            except Exception:
                pass
        with db.connect(write=True) as c:
            c.execute(
                "UPDATE research_runs SET stage='not_attempted',failure='previous stage stopped',updated=? WHERE experiment=? AND stage='reserved'",
                (now(), eid),
            )
            row = owned_pair(c, uid, eid)
            report = json.loads(row["report"])
            recorded = status_for_runs(c, eid)
            complete = (
                all(r["stage"] == "complete" for r in recorded) and len(recorded) == 2
            )
            report.update(
                {
                    "execution_state": "completed" if complete else "stopped",
                    "results": recorded,
                    "summary": "Actual clips and automated transcripts saved. Independent blind listening is still required."
                    if complete
                    else "Execution stopped. Completed clips remain saved; reserved calls are not refunded and no automatic retry occurs.",
                    "execution_error": error,
                    "status": "Needs Review",
                }
            )
            c.execute(
                "UPDATE experiments SET report=? WHERE id=? AND owner=?",
                (dumps(report), eid, uid),
            )
        with JOB_LOCK:
            ACTIVE_JOBS.discard((str(db.path.resolve()), eid))


@router.post("/execute", status_code=202)
def execute(body: Execute, request: Request, background: BackgroundTasks, user=User):
    s = request.app.state.settings
    db = request.app.state.db
    uid = user["id"]
    if not live_owner_matches(s, user):
        raise HTTPException(403, "Live generation is disabled for this account.")
    from .config import legacy_credentials
    key, model, voice = legacy_credentials(s)
    if not all(x.strip() for x in (key, model, voice)):
        raise HTTPException(503, "Private provider configuration is incomplete.")
    reviewer = body.independent_reviewer.strip()
    if len(reviewer) < 2 or reviewer.casefold() in (
        user["name"].casefold(),
        str(user["email"]).casefold(),
        "self",
    ):
        raise HTTPException(400, "Record an independent fluent reviewer's name.")
    eid = body.experiment_id
    with JOB_LOCK, db.connect(write=True) as c:
        row = owned_pair(c, uid, eid)
        report = json.loads(row["report"])
        pair = json.loads(row["input"])
        if body.exact_checksum != "sha256:" + digest(dumps(pair)):
            raise HTTPException(
                409, "Pair changed; review exact text and settings again."
            )
        if pair["language"] != "hi-IN" or pair["expression"] != "neutral":
            raise HTTPException(
                400,
                "Only reviewed Hindi neutral pairs are supported by the configured transport.",
            )
        settings = RunSettings(
            model=model, speaker=voice, pace=Decimal(str(pair["pace"]))
        )
        fingerprint = digest(dumps(settings.model_dump(mode="json")))
        linked = c.execute(
            "SELECT root,idx FROM confirmation_links WHERE experiment=?", (eid,)
        ).fetchone()
        order = ("baseline", "variant")
        if linked:
            from .debugger import paired_evidence

            root = owned_pair(c, uid, linked["root"])
            if paired_evidence(c, uid, root)["eligible_matched_outcome"] != "B":
                raise HTTPException(
                    409,
                    "Original case is no longer eligible for confirmation; inspect the debugger case.",
                )
            root_runs = run_rows(c, linked["root"])
            if len(root_runs) != 2 or any(
                r["settings_digest"] != fingerprint for r in root_runs
            ):
                raise HTTPException(
                    409,
                    "Confirmation must use original provider configuration and exact settings.",
                )
            if linked["idx"] % 2:
                order = ("variant", "baseline")
        if c.execute(
            "SELECT 1 FROM provider_reservations WHERE experiment=?", (eid,)
        ).fetchone():
            raise HTTPException(
                409, "This pair already reserved calls; automatic retries are blocked."
            )
        if c.execute(
            "SELECT 1 FROM research_runs WHERE owner=? AND stage IN ('reserved','tts_started','tts_saved','asr_started')",
            (uid,),
        ).fetchone():
            raise HTTPException(
                409,
                "Another provider job is active or interrupted. Inspect the ledger before new calls.",
            )
        tts, asr = c.execute(
            "SELECT coalesce(sum(tts),0),coalesce(sum(asr),0) FROM provider_reservations"
        ).fetchone()
        from .foundation.jobs import legacy_budget
        legacy_budget(c, s, 4)
        if tts + 2 > s.tts_cap or asr + 2 > s.asr_cap:
            raise HTTPException(409, "Lifetime provider call budget exhausted.")
        c.execute(
            "INSERT INTO provider_reservations VALUES(?,?,?,?,?,?)",
            (ident(), uid, eid, 2, 2, now()),
        )
        rows = []
        for i, role in enumerate(order):
            rid = ident()
            rows.append({"id": rid, "role": role})
            c.execute(
                "INSERT INTO research_runs(id,experiment,owner,role,ordinal,settings_digest,stage,created,updated) VALUES(?,?,?,?,?,?,'reserved',?,?)",
                (rid, eid, uid, role, i, fingerprint, now(), now()),
            )
        report.update(
            {
                "status": "Needs Review",
                "execution_state": "reserved",
                "summary": "Controlled pair reserved; execution will begin. Do not retry automatically.",
                "review_attestation": {
                    "reviewer": reviewer,
                    "checksum": body.exact_checksum,
                    "confirmed_at": now(),
                    "kind": "Owner attestation of independent text review, not listening evidence",
                },
                "results": status_for_runs(c, eid),
            }
        )
        c.execute(
            "UPDATE experiments SET report=? WHERE id=? AND owner=?",
            (dumps(report), eid, uid),
        )
        ACTIVE_JOBS.add((str(db.path.resolve()), eid))
    background.add_task(perform, db, uid, eid, pair, rows, key, settings)
    return report


class CloseInterrupted(BaseModel):
    experiment_id: str
    confirm: Literal[True]


@router.post("/close-interrupted")
def close_interrupted(body: CloseInterrupted, request: Request, user=User):
    db = request.app.state.db
    uid = user["id"]
    eid = body.experiment_id
    with JOB_LOCK, db.connect(write=True) as c:
        row = owned_pair(c, uid, eid)
        if (str(db.path.resolve()), eid) in ACTIVE_JOBS:
            raise HTTPException(409, "The job is still running.")
        unfinished = c.execute(
            "SELECT 1 FROM research_runs WHERE owner=? AND experiment=? AND stage IN ('reserved','tts_started','tts_saved','asr_started')",
            (uid, eid),
        ).fetchone()
        if not unfinished:
            raise HTTPException(409, "There is no interrupted reservation to close.")
        c.execute(
            "UPDATE research_runs SET stage='interrupted',failure='Process exited before completion; no retry.',updated=? WHERE owner=? AND experiment=? AND stage IN ('reserved','tts_started','tts_saved','asr_started')",
            (now(), uid, eid),
        )
        report = json.loads(row["report"])
        report.update(
            {
                "execution_state": "interrupted",
                "status": "Needs Review",
                "summary": "Interrupted reservation closed without additional calls. Reserved call budget remains consumed.",
                "results": status_for_runs(c, eid),
            }
        )
        c.execute(
            "UPDATE experiments SET report=? WHERE owner=? AND id=?",
            (dumps(report), uid, eid),
        )
    return report
