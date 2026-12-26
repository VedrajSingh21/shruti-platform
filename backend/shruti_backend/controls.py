"""ASR-only controls of independently attested correct and deliberately incorrect human recordings."""

import json
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .audio import get_audio
from .auth import require_user
from .config import live_owner_matches
from .catalog import CASES, case_assertions
from .db import digest, dumps, ident, now
from .live import receipt_meta
from .normalize import screen
from .provider import ProviderError, Sarvam

router = APIRouter(prefix="/api/v1/research/controls")
User = Depends(require_user)


class ControlInput(BaseModel):
    sample_id: str
    case_id: str
    known_spoken_text: str = Field(min_length=1, max_length=500)
    truth: Literal["correct", "incorrect"]
    independent_reviewer: str = Field(min_length=2, max_length=100)
    independent_review_confirmed: Literal[True]
    consent_to_provider: Literal[True]
    fictional_only: Literal[True]
    free_credit_confirmed: Literal[True]


def finish(db, uid, eid, wav, key, rules):
    service = None
    with db.connect() as c:
        row = c.execute(
            "SELECT report FROM experiments WHERE owner=? AND id=?", (uid, eid)
        ).fetchone()
        report = json.loads(row["report"])
    try:
        service = Sarvam(key)
        transcript, receipt = service.transcribe(wav)
        result = screen(transcript, rules).model_dump(mode="json")
        report.update(
            {
                "execution_state": "completed",
                "status": "Completed",
                "summary": "ASR control completed. Spoken ground truth is independently attested; automated check is advisory.",
                "transcript": transcript,
                "screen": result,
                "asr_receipt": receipt_meta(receipt),
            }
        )
    except (ProviderError, ValueError, OSError):
        report.update(
            {
                "execution_state": "stopped",
                "status": "Needs Review",
                "summary": "Control execution stopped; reserved ASR call remains consumed.",
            }
        )
    except Exception:
        report.update(
            {
                "execution_state": "stopped",
                "status": "Needs Review",
                "summary": "Control execution interrupted; reserved quota retained.",
            }
        )
    finally:
        if service:
            try:
                service.close()
            except Exception:
                pass
        with db.connect(write=True) as c:
            c.execute(
                "UPDATE experiments SET report=? WHERE owner=? AND id=?",
                (dumps(report), uid, eid),
            )


@router.post("", status_code=202)
def run(body: ControlInput, request: Request, background: BackgroundTasks, user=User):
    db = request.app.state.db
    s = request.app.state.settings
    uid = user["id"]
    from .config import legacy_credentials
    key, _, _ = legacy_credentials(s)
    if not live_owner_matches(s, user) or not key:
        raise HTTPException(
            403, "ASR controls are disabled for this account or not configured."
        )
    if body.independent_reviewer.strip().casefold() in (
        "self",
        user["name"].casefold(),
        str(user["email"]).casefold(),
    ):
        raise ValueError("Independent control reviewer required.")
    case = next((c for c in CASES if c["id"] == body.case_id), None)
    if not case:
        raise LookupError("Case not found.")
    rules = case_assertions(case)
    report, _ = get_audio(db, uid, body.sample_id)
    if (
        report["sourceType"] != "human_reference"
        or not report["rightsAttested"]
        or report["durationMs"] > 30000
    ):
        raise ValueError("Use a rights-attested human reference of at most 30 seconds.")
    wav = get_audio(db, uid, body.sample_id, raw=True)
    if digest(wav) != report["checksumSha256"]:
        raise ValueError("Audio checksum mismatch.")
    known = screen(body.known_spoken_text, rules)
    expected_status = (
        "automated_pass" if body.truth == "correct" else "suspected_mismatch"
    )
    if known.status != expected_status:
        raise ValueError(
            "Known spoken text is not an unambiguous example of the attested correct/incorrect class under this typed checker."
        )
    eid = ident()
    payload = body.model_dump() | {
        "audio_sha256": report["checksumSha256"],
        "assertions": [a.model_dump(mode="json") for a in rules],
    }
    record = {
        "id": eid,
        "title": "ASR-only human control",
        "pillar": "Voice Stress Lab",
        "model": "Sarvam Saaras",
        "voice": "Human control",
        "language": "hi-IN",
        "datasetVersion": "Private recording",
        "benchmarkVersion": "Control v1",
        "status": "Needs Review",
        "verificationStatus": "Partial Review",
        "timestamp": now(),
        "summary": "ASR control reserved. No TTS call. Ground truth is a reviewer attestation.",
        "checksum": "sha256:" + digest(dumps(payload)),
        "sample_id": body.sample_id,
        "audio_sha256": report["checksumSha256"],
        "truth": body.truth,
        "case_id": body.case_id,
        "execution_state": "reserved",
        "reviewer_attestation": body.independent_reviewer,
    }
    with db.connect(write=True) as c:
        if (
            c.execute(
                "SELECT count(*) FROM experiments WHERE owner=?", (uid,)
            ).fetchone()[0]
            >= 200
        ):
            raise ValueError("Experiment limit reached.")
        for row in c.execute(
            "SELECT input FROM experiments WHERE owner=? AND kind='control'", (uid,)
        ):
            if json.loads(row["input"]).get("audio_sha256") == report["checksumSha256"]:
                raise HTTPException(
                    409, "Duplicate control recording; cannot inflate denominators."
                )
        asr = c.execute(
            "SELECT coalesce(sum(asr),0) FROM provider_reservations"
        ).fetchone()[0]
        from .foundation.jobs import legacy_budget
        legacy_budget(c, s, 1)
        if asr + 1 > s.asr_cap:
            raise HTTPException(409, "Lifetime ASR call budget exhausted.")
        c.execute(
            "INSERT INTO experiments VALUES(?,?,?,?,?,?)",
            (eid, uid, "control", dumps(record), dumps(payload), now()),
        )
        c.execute(
            "INSERT INTO provider_reservations VALUES(?,?,?,?,?,?)",
            (ident(), uid, eid, 0, 1, now()),
        )
    background.add_task(finish, db, uid, eid, wav, key, rules)
    return record


@router.get("")
def report(request: Request, user=User):
    with request.app.state.db.connect() as c:
        rows = [
            json.loads(r["report"])
            for r in c.execute(
                "SELECT report FROM experiments WHERE owner=? AND kind='control' ORDER BY created",
                (user["id"],),
            )
        ]
    counts = {
        "correct_resolved": 0,
        "incorrect_resolved": 0,
        "false_alarms": 0,
        "missed_errors": 0,
        "unresolved": 0,
    }
    for row in rows:
        state = (row.get("screen") or {}).get("status")
        if state not in ("automated_pass", "suspected_mismatch"):
            counts["unresolved"] += 1
            continue
        if row["truth"] == "correct":
            counts["correct_resolved"] += 1
            counts["false_alarms"] += state == "suspected_mismatch"
        else:
            counts["incorrect_resolved"] += 1
            counts["missed_errors"] += state == "automated_pass"
    return {
        "counts": counts,
        "controls": rows,
        "scope": "Human spoken ground truth is independently attested; conditional on the typed checker accepting supplied labels. No general ASR accuracy claim.",
    }
