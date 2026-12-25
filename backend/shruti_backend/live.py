"""One opt-in, owner-only controlled pair; never execute a queue automatically."""

import json
import os
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .audio import measure, store_audio
from .auth import require_user
from .db import digest, dumps, ident, now
from .models import RunSettings
from .provider import ProviderError, Sarvam

router = APIRouter(prefix="/api/v1/tts")


class Execute(BaseModel):
    experiment_id: str
    exact_checksum: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    independent_reviewer: str = Field(min_length=2, max_length=100)
    independent_review_confirmed: Literal[True]
    free_credit_confirmed: Literal[True]
    fictional_only: Literal[True]


@router.post("/execute")
def execute(body: Execute, request: Request, user=Depends(require_user)):
    s = request.app.state.settings
    db = request.app.state.db
    uid = user["id"]
    # Exact stable GitHub identity or explicitly configured local account email.
    identity = (
        ("github:" + user["github_id"])
        if user["github_id"]
        else "local:" + str(user["email"])
    )
    if not s.live_enabled or s.live_owner != identity:
        raise HTTPException(403, "Live generation is disabled for this account.")
    key = os.getenv("SARVAM_API_KEY", "")
    model = os.getenv("SARVAM_TTS_MODEL", "")
    voice = os.getenv("SARVAM_TTS_VOICE", "")
    if not all((key, model, voice)):
        raise HTTPException(503, "Private provider configuration is incomplete.")
    if body.independent_reviewer.strip().casefold() in (
        user["name"].casefold(),
        str(user["email"]).casefold(),
        "self",
    ):
        raise HTTPException(400, "Record an independent fluent reviewer's name.")
    with db.connect(write=True) as c:
        row = c.execute(
            "SELECT * FROM experiments WHERE id=? AND owner=? AND kind='pair'",
            (body.experiment_id, uid),
        ).fetchone()
        if not row:
            raise LookupError("Pair not found")
        report = json.loads(row["report"])
        pair = json.loads(row["input"])
        if body.exact_checksum != "sha256:" + digest(dumps(pair)):
            raise HTTPException(
                409, "Pair changed; review the exact text and settings again."
            )
        if pair["language"] != "hi-IN" or pair["expression"] != "neutral":
            raise HTTPException(
                400,
                "Only reviewed Hindi neutral pairs are supported by this beta transport.",
            )
        if c.execute(
            "SELECT 1 FROM provider_reservations WHERE experiment=?",
            (body.experiment_id,),
        ).fetchone():
            raise HTTPException(
                409,
                "This pair already reserved provider calls; automatic retries are blocked.",
            )
        tts, asr = c.execute(
            "SELECT coalesce(sum(tts),0),coalesce(sum(asr),0) FROM provider_reservations"
        ).fetchone()
        if tts + 2 > s.tts_cap or asr + 2 > s.asr_cap:
            raise HTTPException(409, "Lifetime provider call budget exhausted.")
        c.execute(
            "INSERT INTO provider_reservations VALUES(?,?,?,?,?,?)",
            (ident(), uid, body.experiment_id, 2, 2, now()),
        )
        report["status"] = "Needs Review"
        report["summary"] = (
            "Provider calls reserved; execution started. Do not retry automatically."
        )
        c.execute(
            "UPDATE experiments SET report=? WHERE id=? AND owner=?",
            (dumps(report), body.experiment_id, uid),
        )
    service = Sarvam(key)
    results = []
    settings = RunSettings(model=model, speaker=voice, pace=Decimal(str(pair["pace"])))
    try:
        for role in ("baseline", "variant"):
            wav, receipt = service.synthesize(pair[role], settings)
            a, m = measure(
                wav, role + " • controlled synthesis", "hi-IN", "", "ai_generated"
            )
            stored = store_audio(db, uid, wav, a, m)
            # Save actual clip even if subsequent transcription fails.
            results.append(
                {
                    "role": role,
                    "sample_id": stored["id"],
                    "sha256": stored["checksumSha256"],
                    "tts_request_id": receipt.request_id,
                }
            )
            transcript, asr = service.transcribe(wav)
            results[-1].update(
                {"transcript": transcript, "asr_request_id": asr.request_id}
            )
            with db.connect(write=True) as c:
                stored["transcript"] = transcript
                c.execute(
                    "UPDATE audio SET report=? WHERE owner=? AND id=?",
                    (dumps(stored), uid, stored["id"]),
                )
        report["summary"] = (
            "Controlled clips and automated transcripts saved. Independent listening and typed assertions still required."
        )
    except (ProviderError, ValueError, OSError):
        report["summary"] = (
            "Provider execution stopped. Any completed audio is saved; reserved quota is not refunded. No automatic retry."
        )
    finally:
        service.close()
        report["results"] = results
        report["review_attestation"] = {
            "reviewer": body.independent_reviewer,
            "checksum": body.exact_checksum,
            "confirmed_at": now(),
            "kind": "self-attestation of independent text review, not listening evidence",
        }
        with db.connect(write=True) as c:
            c.execute(
                "UPDATE experiments SET report=? WHERE id=? AND owner=?",
                (dumps(report), body.experiment_id, uid),
            )
    return report
