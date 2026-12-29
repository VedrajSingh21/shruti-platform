"""Persistent at-most-one-dispatch provider jobs, cancellation and usage ledger."""

from __future__ import annotations

import json
import logging
import threading
import time

from fastapi import HTTPException

from ..config import foundation_ready
from ..db import digest, dumps, ident, now
from ..provider import ProviderError
from .assets import put, read, workspace
from .capabilities import BASE
from .contracts import ASR, OPERATION, Document, validate_operation
from .providers import Cancelled, SarvamAdapter, valid_wav

LOG = logging.getLogger("shruti.foundation")
LEASE = 900
TERMINAL = {"completed", "failed", "cancelled"}


def log(event, **fields):
    LOG.info(dumps({"event": event, **fields}))


def owned(c, owner, jid):
    r = c.execute(
        "SELECT * FROM shared_jobs WHERE owner=? AND id=?", (owner, jid)
    ).fetchone()
    if not r:
        raise HTTPException(404, "Job not found.")
    return dict(r)


def view(row):
    fields = (
        "id",
        "workspace",
        "operation",
        "model_alias",
        "status",
        "input_ref",
        "output_ref",
        "created",
        "started",
        "finished",
        "updated",
        "progress",
        "attempts",
        "provider_status",
        "retry_after",
        "error_code",
        "outcome_unknown",
    )
    out = {k: row[k] for k in fields}
    out["workspace_id"] = out.pop("workspace")
    out["state"] = out["status"]
    out["outcome_unknown"] = bool(out["outcome_unknown"])
    out["replay_blocked"] = bool(
        out["outcome_unknown"]
        or out["status"] in ("queued", "running", "cancellation_requested")
        or out["error_code"]
        in (
            "provider_output_storage_failed",
            "sensitive_response_rejected",
            "cancelled_after_provider_finished",
        )
    )
    out["receipt"] = json.loads(row["receipt"]) if row["receipt"] else None
    out["remote_reference_recorded"] = bool(row["provider_job"])
    return out


def list_jobs(c, owner, wid, limit, offset):
    if wid:
        workspace(c, owner, wid)
    where = "owner=? AND (? IS NULL OR workspace=?)"
    args = (owner, wid, wid)
    total = c.execute(
        "SELECT count(*) FROM shared_jobs WHERE " + where, args
    ).fetchone()[0]
    rows = c.execute(
        "SELECT * FROM shared_jobs WHERE "
        + where
        + " ORDER BY created DESC,id LIMIT ? OFFSET ?",
        (*args, limit, offset),
    ).fetchall()
    return {
        "items": [view(dict(r)) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def reserved_calls(c):
    shared = c.execute(
        "SELECT count(*) FROM shared_usage WHERE state!='cancelled'"
    ).fetchone()[0]
    legacy = c.execute(
        "SELECT coalesce(sum(tts+asr),0) FROM provider_reservations"
    ).fetchone()[0]
    return shared + legacy


def legacy_budget(c, settings, additional):
    if settings.foundation_enabled and (
        not settings.foundation_free_credits
        or reserved_calls(c) + additional > settings.foundation_call_cap
    ):
        raise HTTPException(429, "Shared provider request budget exhausted.")


def private_values(settings):
    public_models = BASE["speech_generation"]["models"]
    values = [settings.provider_key]
    if settings.preview_model not in public_models:
        values.append(settings.preview_model)
        # Private persona identifiers may be sensitive; common public voice
        # names remain legitimate content rather than credentials.
        if len(settings.preview_voice) >= 8:
            values.append(settings.preview_voice)
        if len(settings.preview_voice_two) >= 8:
            values.append(settings.preview_voice_two)
    return [v for v in values if v]


def bind_key(c, uid, wid, key, fingerprint, jid):
    if (
        c.execute(
            "SELECT count(*) FROM shared_job_keys WHERE owner=?", (uid,)
        ).fetchone()[0]
        >= 2000
    ):
        raise HTTPException(409, "Provider request key limit reached.")
    c.execute(
        "INSERT INTO shared_job_keys VALUES(?,?,?,?,?,?)",
        (wid, uid, key, jid, fingerprint, now()),
    )


def configuration_digest(settings, alias):
    # Pin the credential/configuration at submission; the exact private values
    # never appear in the API response or job receipt.
    return digest(
        dumps(
            [
                settings.provider_key,
                alias,
                settings.preview_model if alias == "configured-preview" else "",
                settings.preview_voice if alias == "configured-preview" else "",
                *(
                    [settings.asr_batch_storage_host, settings.asr_batch_free_credits]
                    if alias == "saaras:v4" and settings.asr_batch_storage_host
                    else []
                ),
                *(
                    [settings.preview_voice_two, settings.preview_voice_two_language]
                    if alias == "configured-preview" and settings.preview_voice_two
                    else []
                ),
                *(
                    [settings.preview_voice_language]
                    if alias == "configured-preview"
                    and settings.preview_voice_language != "hi-IN"
                    else []
                ),
            ]
        )
    )


def enqueue(c, settings, user, body, *, active_limit=5):
    uid, wid = user["id"], body.workspace_id
    workspace(c, uid, wid)
    op = body.input
    spec = op.model_dump(mode="json")
    if isinstance(op, ASR):
        # Preserve v10 idempotency for the old, untimed synchronous contract.
        for key in ("timestamp_granularity", "batch", "diarization", "num_speakers"):
            if not spec.get(key):
                spec.pop(key, None)
    encoded = dumps(spec)
    # Do not accept accidental pasted server credentials or private identifiers
    # as text input. Only the configured preview alias is a valid model name.
    if any(value and value in encoded for value in private_values(settings)):
        raise HTTPException(
            422, "Provider input contains private server configuration."
        )
    fingerprint = digest(encoded)
    prior = c.execute(
        """SELECT j.* FROM shared_job_keys k JOIN shared_jobs j
           ON j.id=k.job AND j.workspace=k.workspace AND j.owner=k.owner
           WHERE k.workspace=? AND k.owner=? AND k.idempotency_key=?""",
        (wid, uid, body.idempotency_key),
    ).fetchone()
    if prior:
        if prior["fingerprint"] != fingerprint:
            raise HTTPException(
                409, "Idempotency key already used for different input."
            )
        return view(dict(prior))
    # Independent browser tabs may choose different keys for the same pending
    # request. Keep an alias permanently, so a late retry cannot start a second
    # billable operation after the original completes. Uncertain dispatched
    # inputs also remain blocked until an operator reconciles them.
    duplicate = c.execute(
        """SELECT * FROM shared_jobs WHERE workspace=? AND owner=? AND fingerprint=?
           AND (status IN ('queued','running','cancellation_requested') OR outcome_unknown=1
                OR error_code IN ('provider_output_storage_failed','sensitive_response_rejected','cancelled_after_provider_finished'))
           ORDER BY CASE WHEN outcome_unknown=1 THEN 0 ELSE 1 END,created,id LIMIT 1""",
        (wid, uid, fingerprint),
    ).fetchone()
    if duplicate:
        bind_key(c, uid, wid, body.idempotency_key, fingerprint, duplicate["id"])
        return view(dict(duplicate))
    validate_operation(settings, op)
    if not foundation_ready(settings, user):
        raise HTTPException(
            503, "Live provider jobs disabled or free-credit configuration unavailable."
        )
    if op.operation not in settings.foundation_operations:
        raise HTTPException(403, "This operation is outside the authorized live acceptance session.")
    # Immutable exact content ref; no cross-workspace link or re-label.
    if isinstance(op, (ASR, Document)):
        row, raw = read(c, uid, op.asset_id, wid)
        if isinstance(op, ASR):
            if row["mime"] != "audio/wav" or row["kind"] not in {
                "original_audio",
                "generated_audio",
                "processed_audio",
            }:
                raise HTTPException(422, "An audio asset is required.")
            try:
                if valid_wav(raw) > (600 if op.batch else 30):
                    raise HTTPException(
                        422,
                        "Recognition recording exceeds the configured adapter limit.",
                    )
            except ProviderError:
                raise HTTPException(422, "Invalid recording.") from None
        elif row["kind"] != "uploaded_document" or row["mime"] != "application/pdf":
            raise HTTPException(422, "A PDF document asset is required.")
        if any(value.encode() in raw for value in private_values(settings)):
            raise HTTPException(
                422, "Provider asset contains private server configuration."
            )
        spec["input_asset_sha256"] = row["checksum"]
    if (
        c.execute("SELECT count(*) FROM shared_jobs WHERE owner=?", (uid,)).fetchone()[
            0
        ]
        >= 500
    ):
        raise HTTPException(409, "Job history limit reached.")
    if (
        c.execute(
            "SELECT count(*) FROM shared_jobs WHERE owner=? AND status IN ('queued','running','cancellation_requested')",
            (uid,),
        ).fetchone()[0]
        >= active_limit
    ):
        raise HTTPException(429, "Too many active provider jobs.")
    # Conservative lifetime reservation gate, including historical provider reservations.
    if reserved_calls(c) >= settings.foundation_call_cap:
        raise HTTPException(429, "Configured provider request budget exhausted.")
    # The request is authorized for this exact server configuration. If the
    # key or private model changes before dispatch, require a new reviewed job.
    config_pin = configuration_digest(settings, op.model)
    ref = put(
        c,
        uid,
        wid,
        "provider_input",
        "application/json",
        dumps(spec).encode(),
        origin="provider_input",
    )
    jid, ts = ident(), now()
    c.execute(
        """INSERT INTO shared_jobs(id,workspace,owner,operation,model_alias,idempotency_key,fingerprint,input_ref,status,created,updated)
                 VALUES(?,?,?,?,?,?,?,?,'queued',?,?)""",
        (
            jid,
            wid,
            uid,
            op.operation,
            op.model,
            body.idempotency_key,
            fingerprint,
            ref["id"],
            ts,
            ts,
        ),
    )
    bind_key(c, uid, wid, body.idempotency_key, fingerprint, jid)
    c.execute("INSERT INTO shared_job_configs VALUES(?,?,?)", (jid, config_pin, ts))
    c.execute(
        """INSERT INTO shared_usage(job,workspace,owner,operation,state,created,updated)
                 VALUES(?,?,?,?,'reserved',?,?)""",
        (jid, wid, uid, op.operation, ts, ts),
    )
    return view(owned(c, uid, jid))


def cancel(c, uid, jid):
    row = owned(c, uid, jid)
    if row["status"] in TERMINAL or row["status"] == "cancellation_requested":
        return view(row)
    ts = now()
    if row["status"] == "queued":
        c.execute(
            "UPDATE shared_jobs SET status='cancelled',finished=?,updated=? WHERE id=?",
            (ts, ts, jid),
        )
        c.execute(
            "UPDATE shared_usage SET state='cancelled',updated=? WHERE job=?", (ts, jid)
        )
    else:
        c.execute(
            "UPDATE shared_jobs SET status='cancellation_requested',updated=? WHERE id=?",
            (ts, jid),
        )
    return view(owned(c, uid, jid))


def recover(c, clock):
    expired = c.execute(
        "SELECT id,dispatched,status FROM shared_jobs WHERE status IN ('running','cancellation_requested') AND lease_until<=?",
        (clock,),
    ).fetchall()
    for row in expired:
        ts = now()
        dispatched = bool(row["dispatched"])
        cancelled = row["status"] == "cancellation_requested"
        state = "cancelled" if cancelled else "failed"
        c.execute(
            """UPDATE shared_jobs SET status=?,error_code=?,outcome_unknown=?,finished=?,updated=?,lease_token=NULL,lease_until=NULL
                     WHERE id=?""",
            (
                state,
                "interrupted_outcome_unknown"
                if dispatched
                else "interrupted_before_dispatch",
                int(dispatched),
                ts,
                ts,
                row["id"],
            ),
        )
        c.execute(
            "UPDATE shared_usage SET state=?,updated=? WHERE job=?",
            ("unknown" if dispatched else "cancelled", ts, row["id"]),
        )


def claim(db, clock=None, *, dispatch_enabled=True):
    clock = int(time.time()) if clock is None else clock
    with db.connect(write=True) as c:
        recover(c, clock)
        if not dispatch_enabled:
            return None
        # Persisted throttling. A rate-limit response never auto-replays its job;
        # other queued jobs wait until the server's backoff window expires.
        if c.execute(
            """SELECT 1 FROM shared_jobs WHERE provider_status IN (429,402,403)
                   AND cast(strftime('%s',finished) AS INTEGER) +
                       CASE WHEN provider_status=429 THEN max(1,coalesce(retry_after,60)) ELSE 3600 END > ?
                   LIMIT 1""",
            (clock,),
        ).fetchone():
            return None
        row = c.execute(
            "SELECT * FROM shared_jobs WHERE status='queued' ORDER BY created,id LIMIT 1"
        ).fetchone()
        if not row:
            return None
        ts = now()
        c.execute(
            """UPDATE shared_jobs SET status='running',started=?,updated=?,progress=10,attempts=1,lease_token=?,lease_until=?
                     WHERE id=? AND status='queued'""",
            (ts, ts, ident(), clock + LEASE, row["id"]),
        )
        return owned(c, row["owner"], row["id"])


def check(c, job):
    row = owned(c, job["owner"], job["id"])
    if row["lease_token"] != job["lease_token"] or row["status"] != "running":
        raise Cancelled()
    return row


def mark_dispatch(db, job):
    with db.connect(write=True) as c:
        row = check(c, job)
        if row["dispatched"]:
            raise ProviderError(
                "shared", kind="already_dispatched", outcome_unknown=True
            )
        ts = now()
        if (
            c.execute(
                "UPDATE shared_jobs SET dispatched=1,progress=25,updated=? WHERE id=? AND dispatched=0",
                (ts, job["id"]),
            ).rowcount
            != 1
        ):
            raise ProviderError(
                "shared", kind="already_dispatched", outcome_unknown=True
            )
        c.execute(
            "UPDATE shared_usage SET state='started',updated=? WHERE job=?",
            (ts, job["id"]),
        )


def mark_remote(db, job, remote):
    with db.connect(write=True) as c:
        row = owned(c, job["owner"], job["id"])
        if row["lease_token"] != job["lease_token"]:
            raise Cancelled()
        c.execute(
            "UPDATE shared_jobs SET provider_job=?,progress=50,updated=? WHERE id=?",
            (remote, now(), job["id"]),
        )


def receipt_meta(receipt):
    # No arbitrary provider strings, error bodies, warning text or content in job/usage metadata.
    usage = {
        k: v
        for k, v in (receipt.usage or {}).items()
        if k
        in {
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "pages_total",
            "pages_processed",
            "pages_succeeded",
            "pages_failed",
            "input_characters",
            "audio_duration_seconds",
        }
        and type(v) in (int, float)
        and 0 <= v <= 10**10
    }
    return {
        "request_id_digest": digest(receipt.request_id)
        if isinstance(receipt.request_id, str) and receipt.request_id
        else None,
        "latency_ms": max(0, receipt.latency_ms),
        "warning_count": min(len(receipt.warnings or []), 1000),
        "provider_usage": usage or None,
    }


def finish(db, job, *, result=None, error=None, cancelled=False, settings=None):
    with db.connect(write=True) as c:
        row = owned(c, job["owner"], job["id"])
        if row["lease_token"] != job["lease_token"] or row["status"] not in (
            "running",
            "cancellation_requested",
        ):
            return False
        ts = now()
        status, usage, unknown = "failed", "failed", False
        code, http, retry = None, None, None
        output = None
        receipt = None
        if cancelled or row["status"] == "cancellation_requested":
            status = "cancelled"
            unknown = bool(row["dispatched"])
            usage = "unknown" if unknown else "cancelled"
            code = "cancelled_after_dispatch" if unknown else None
            if row["dispatched"] and result is not None:
                receipt = receipt_meta(result.receipt)
                usage, unknown, code = (
                    "completed",
                    False,
                    "cancelled_after_provider_finished",
                )
            elif row["dispatched"] and error is not None:
                unknown = error.outcome_unknown
                usage = "unknown" if unknown else "failed"
                http, retry = error.status, error.retry_after
        elif error:
            code = error.kind
            http = error.status
            retry = error.retry_after
            unknown = bool(row["dispatched"] and error.outcome_unknown)
            usage = (
                "unknown"
                if unknown
                else ("failed" if row["dispatched"] else "cancelled")
            )
        elif result is not None:
            # The adapter returned a validated result. Preserve its usage even
            # if the private output cannot be stored. Never replay this input
            # automatically, and never mark the job completed without bytes.
            receipt = receipt_meta(result.receipt)
            usage = "completed"
            raw = (
                result.data
                if isinstance(result.data, bytes)
                else dumps(result.data).encode()
            )
            if settings and any(v.encode() in raw for v in private_values(settings)):
                code = "sensitive_response_rejected"
            else:
                c.execute("SAVEPOINT save_provider_output")
                try:
                    output = put(
                        c,
                        row["owner"],
                        row["workspace"],
                        result.kind,
                        result.mime,
                        raw,
                        origin="provider_output",
                        source_ref=job["id"],
                    )["id"]
                except HTTPException:
                    c.execute("ROLLBACK TO save_provider_output")
                    c.execute("RELEASE save_provider_output")
                    code = "provider_output_storage_failed"
                else:
                    c.execute("RELEASE save_provider_output")
                    status = "completed"
        else:
            code = "internal_error"
            unknown = bool(row["dispatched"])
            usage = "unknown" if unknown else "cancelled"
        c.execute(
            """UPDATE shared_jobs SET status=?,progress=?,output_ref=?,error_code=?,provider_status=?,retry_after=?,
                     outcome_unknown=?,receipt=?,finished=?,updated=?,lease_token=NULL,lease_until=NULL WHERE id=?""",
            (
                status,
                100 if status == "completed" else row["progress"],
                output,
                code,
                http,
                retry,
                int(unknown),
                dumps(receipt) if receipt else None,
                ts,
                ts,
                job["id"],
            ),
        )
        c.execute(
            "UPDATE shared_usage SET state=?,provider_usage=?,request_id=?,updated=? WHERE job=?",
            (
                usage,
                dumps(receipt["provider_usage"])
                if receipt and receipt["provider_usage"]
                else None,
                receipt["request_id_digest"] if receipt else None,
                ts,
                job["id"],
            ),
        )
    log(
        "provider_job_finished",
        job_id=job["id"],
        operation=job["operation"],
        status=status,
        error_code=code,
    )
    return True


def process_one(db, settings, provider_factory=SarvamAdapter):
    job = claim(
        db,
        dispatch_enabled=bool(
            settings.foundation_enabled
            and settings.foundation_free_credits
            and settings.foundation_call_cap > 0
            and settings.provider_key
            and settings.live_enabled
            and settings.live_owner
        ),
    )
    if not job:
        return False
    provider = None
    try:
        with db.connect() as c:
            user = dict(
                c.execute("SELECT * FROM users WHERE id=?", (job["owner"],)).fetchone()
            )
            if (
                not foundation_ready(settings, user)
                or reserved_calls(c) > settings.foundation_call_cap
            ):
                raise ProviderError("shared", kind="live_configuration_unavailable")
            _, blob = read(c, job["owner"], job["input_ref"], job["workspace"])
            stored = json.loads(blob)
            sha = stored.pop("input_asset_sha256", None)
            pin = c.execute(
                "SELECT configuration_digest FROM shared_job_configs WHERE job=?",
                (job["id"],),
            ).fetchone()
            expected = pin[0] if pin else None
            # Existing queued v8 jobs lack a credential binding; fail before
            # dispatch rather than spend under an unpinned account.
            stored.pop("configuration_digest", None)
            if digest(dumps(stored)) != job["fingerprint"]:
                raise ProviderError("shared", kind="input_fingerprint_mismatch")
            op = OPERATION.validate_python(stored)
            if op.operation not in settings.foundation_operations:
                raise ProviderError("shared", kind="live_operation_not_authorized")
            validate_operation(settings, op)
            if not expected or expected != configuration_digest(settings, op.model):
                raise ProviderError("shared", kind="provider_configuration_changed")
            if op.operation != job["operation"] or op.model != job["model_alias"]:
                raise ProviderError("shared", kind="input_operation_mismatch")
            raw = None
            if isinstance(op, (ASR, Document)):
                row, raw = read(c, job["owner"], op.asset_id, job["workspace"])
                if row["checksum"] != sha:
                    raise ProviderError("shared", kind="input_changed")
        provider = provider_factory(settings)
        mark_dispatch(db, job)

        def check_cancel():
            with db.connect() as c:
                check(c, job)

        result = provider.execute(
            op,
            raw,
            job["id"],
            on_remote=lambda remote: mark_remote(db, job, remote),
            check_cancel=check_cancel,
        )
        finish(db, job, result=result, settings=settings)
    except Cancelled:
        finish(db, job, cancelled=True)
    except ProviderError as e:
        finish(db, job, error=e)
    except Exception:  # noqa: BLE001 - do not leak private input or replay a provider call
        # No exception trace, raw input, URL, or provider response in public logs.
        LOG.error(dumps({"event": "provider_job_internal_error", "job_id": job["id"]}))
        finish(
            db,
            job,
            error=ProviderError("shared", kind="internal_error", outcome_unknown=True),
        )
    finally:
        if provider:
            provider.close()
    return True


class Worker:
    def __init__(self, db, settings, provider_factory=SarvamAdapter):
        self.db, self.settings, self.provider_factory = db, settings, provider_factory
        self.stop = threading.Event()
        self.thread = threading.Thread(
            target=self.run, name="shruti-shared-jobs", daemon=True
        )

    def run(self):
        from ..beta_lab.service import advance_one as advance_beta
        from ..studio.materialize import reconcile_one
        from ..transcription.materialize import reconcile_one as reconcile_transcript

        while not self.stop.is_set():
            try:
                if reconcile_one(self.db, self.settings) or reconcile_transcript(
                    self.db, self.settings
                ):
                    continue
                if advance_beta(self.db, self.settings):
                    continue
                if process_one(self.db, self.settings, self.provider_factory):
                    continue
            except Exception:  # noqa: BLE001 - do not leak private input or replay a provider call
                LOG.error(dumps({"event": "shared_worker_poll_failed"}))
            self.stop.wait(5 if getattr(self.db, "backend", "") == "postgresql" else 0.5)

    def start(self):
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=5)
