"""Private research state, explicit blind listening invitations, and repeat summaries."""

import json
import secrets
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .auth import require_user
from .config import live_owner_matches
from .db import digest, dumps, ident, now
from .models import Assertion

router = APIRouter(prefix="/api/v1/research")
User = Depends(require_user)
JUDGMENTS = (
    "human_verified_pass",
    "human_confirmed_speech_failure",
    "unresolved_evaluation",
)


def owned_pair(c, uid, eid):
    row = c.execute(
        "SELECT * FROM experiments WHERE id=? AND owner=? AND kind='pair'", (eid, uid)
    ).fetchone()
    if not row:
        raise LookupError("Pair not found.")
    return row


def assertions(pair):
    return [Assertion.model_validate(a) for a in pair.get("assertions", [])]


def run_rows(c, eid):
    return c.execute(
        "SELECT * FROM research_runs WHERE experiment=? ORDER BY ordinal", (eid,)
    ).fetchall()


def status_for_runs(c, eid):
    rows = run_rows(c, eid)
    return [
        {
            k: r[k]
            for k in (
                "id",
                "role",
                "ordinal",
                "stage",
                "sample_id",
                "audio_digest",
                "transcript",
                "failure",
                "created",
                "updated",
                "settings_digest",
            )
        }
        | {
            "tts_receipt": json.loads(r["tts_receipt"]) if r["tts_receipt"] else None,
            "asr_receipt": json.loads(r["asr_receipt"]) if r["asr_receipt"] else None,
            "automated_screen": json.loads(r["automated_screen"])
            if r["automated_screen"]
            else None,
        }
        for r in rows
    ]


def record_run(db, rid, stage, **kwargs):
    allowed = {
        "sample_id",
        "audio_digest",
        "transcript",
        "tts_receipt",
        "asr_receipt",
        "automated_screen",
        "failure",
    }
    if set(kwargs) - allowed:
        raise ValueError("Invalid run fields.")
    with db.connect(write=True) as c:
        params = {**kwargs, "stage": stage, "updated": now()}
        for k in ("tts_receipt", "asr_receipt", "automated_screen"):
            if k in params:
                params[k] = dumps(params[k])
        c.execute(
            "UPDATE research_runs SET "
            + ",".join(k + "=?" for k in params)
            + " WHERE id=?",
            (*params.values(), rid),
        )


def summary(c, eid):
    rows = run_rows(c, eid)
    invite = c.execute(
        "SELECT * FROM listening_invites WHERE experiment=?", (eid,)
    ).fetchone()
    observations = {}
    if invite:
        for t in c.execute(
            "SELECT r.role,t.judgment,t.heard,t.heard_at,t.judged_at FROM listening_trials t JOIN research_runs r ON r.id=t.run_id WHERE invite=?",
            (invite["id"],),
        ):
            observations[t["role"]] = {
                "heard": t["heard"],
                "heard_at": t["heard_at"],
                "judgment": t["judgment"],
                "judged_at": t["judged_at"],
            }
    a, b = (observations.get(k, {}).get("judgment") for k in ("baseline", "variant"))
    code = None
    if a in JUDGMENTS[:2] and b in JUDGMENTS[:2]:
        code = {
            ("human_verified_pass", "human_verified_pass"): "A",
            ("human_verified_pass", "human_confirmed_speech_failure"): "B",
            ("human_confirmed_speech_failure", "human_verified_pass"): "C",
            ("human_confirmed_speech_failure", "human_confirmed_speech_failure"): "D",
        }[(a, b)]
    return {
        "run_count": len(rows),
        "clips_saved": sum(bool(r["sample_id"]) for r in rows),
        "observations": observations,
        "matched_outcome": code or "unresolved",
        "reviewer_claimed": bool(invite and invite["reviewer"]),
        "invitation_active": bool(
            invite and not invite["revoked"] and invite["expires"] > int(time.time())
        ),
        "invitation_revoked": bool(invite and invite["revoked"]),
        "identical_clip_digests": len(rows) == 2
        and bool(rows[0]["audio_digest"])
        and rows[0]["audio_digest"] == rows[1]["audio_digest"],
        "scope": "Separate signed-in reviewer, recorded listening attestations; no automatic or identity-verified human judgment.",
    }


@router.get("/readiness")
def readiness(request: Request, user=User):
    import os

    s = request.app.state.settings
    db = request.app.state.db
    with db.connect() as c:
        tts, asr = c.execute(
            "SELECT coalesce(sum(tts),0),coalesce(sum(asr),0) FROM provider_reservations"
        ).fetchone()
        schema = c.execute("PRAGMA user_version").fetchone()[0]
        active = bool(
            c.execute(
                "SELECT 1 FROM research_runs WHERE owner=? AND stage IN ('reserved','tts_started','tts_saved','asr_started')",
                (user["id"],),
            ).fetchone()
        )
    configured = all(
        os.getenv(k, "").strip()
        for k in ("SARVAM_API_KEY", "SARVAM_TTS_MODEL", "SARVAM_TTS_VOICE")
    )
    enabled = live_owner_matches(s, user)
    return {
        "database": "ready",
        "schema_version": schema,
        "oauth_configured": bool(
            (s.github_id and s.github_secret or s.google_configured)
            and (s.smtp_configured or s.development_auth)
        ),
        "live_enabled_for_account": enabled,
        "provider_configured": configured if enabled else False,
        "remaining_tts_reservations": max(0, s.tts_cap - tts) if enabled else 0,
        "remaining_asr_reservations": max(0, s.asr_cap - asr) if enabled else 0,
        "can_reserve_pair": enabled
        and not active
        and configured
        and tts + 2 <= s.tts_cap
        and asr + 2 <= s.asr_cap,
        "note": "Configuration is not proof of provider access or free credits. No provider request was made.",
    }


def debugger_listening(c, eid, eligible_outcome):
    recorded = summary(c, eid)
    return {
        **recorded,
        "recorded_matched_outcome": recorded["matched_outcome"],
        "matched_outcome": eligible_outcome or "unresolved",
    }


@router.get("/pairs/{eid}")
def pair_detail(eid: str, request: Request, user=User):
    from .debugger import diagnose_pair

    db = request.app.state.db
    with db.connect() as c:
        c.execute("BEGIN")
        row = owned_pair(c, user["id"], eid)
        diagnostic = diagnose_pair(c, user["id"], eid)
        repeated = diagnostic["confirmation"]
        reports = [
            {
                "experiment_id": run["experiment_id"],
                "index": run["index"],
                **debugger_listening(c, run["experiment_id"], run["eligible_outcome"]),
            }
            for run in repeated["runs"]
        ]
        confirmation = {
            "root": repeated["root"],
            "repeat_count": repeated["repeat_count"],
            "counts": repeated["outcomes"],
            "baseline_failures": repeated["baseline_failures"],
            "variant_failures": repeated["variant_failures"],
            "threshold_reached": repeated["threshold_reached"],
            "repeats": reports,
            "scope": repeated["scope"],
        }
        return {
            "record": json.loads(row["report"]),
            "draft": json.loads(row["input"]),
            "runs": status_for_runs(c, eid),
            "listening": debugger_listening(
                c, eid, diagnostic["pair"]["eligible_matched_outcome"]
            ),
            "confirmation": confirmation,
            "debugger_next_step": diagnostic["recommended_next_step"],
        }


class InviteInput(BaseModel):
    rights_to_share: Literal[True]
    independent_listening: Literal[True]


@router.post("/pairs/{eid}/invite")
def invite(eid: str, body: InviteInput, request: Request, user=User):
    db = request.app.state.db
    uid = user["id"]
    token = secrets.token_urlsafe(32)
    with db.connect(write=True) as c:
        owned_pair(c, uid, eid)
        runs = run_rows(c, eid)
        if len(runs) != 2 or not all(r["sample_id"] for r in runs):
            raise HTTPException(
                409, "Both actual clips must be saved before a blind invitation."
            )
        previous = c.execute(
            "SELECT * FROM listening_invites WHERE experiment=?", (eid,)
        ).fetchone()
        if previous:
            if previous["reviewer"]:
                raise HTTPException(409, "A reviewer already claimed this invitation.")
            # Replacement revokes an unclaimed token; no reviewer data overwritten.
            c.execute("DELETE FROM listening_invites WHERE id=?", (previous["id"],))
        iid = ident()
        c.execute(
            "INSERT INTO listening_invites(id,experiment,owner,token_digest,expires,created) VALUES(?,?,?,?,?,?)",
            (iid, eid, uid, digest(token), int(time.time()) + 86400, now()),
        )
        ordered = list(runs)
        secrets.SystemRandom().shuffle(ordered)
        for i, r in enumerate(ordered, 1):
            c.execute(
                "INSERT INTO listening_trials(id,invite,run_id,sequence) VALUES(?,?,?,?)",
                (ident(), iid, r["id"], i),
            )
    return {
        "invitation_code": token,
        "expires_hours": 24,
        "scope": "Manually share only with an independent consenting reviewer. Code can be claimed once by a different authenticated account.",
    }


class ClaimInput(BaseModel):
    code: str = Field(min_length=20, max_length=100)


@router.post("/listening/claim")
def claim(body: ClaimInput, request: Request, user=User):
    db = request.app.state.db
    uid = user["id"]
    with db.connect(write=True) as c:
        r = c.execute(
            "SELECT * FROM listening_invites WHERE token_digest=? AND revoked=0 AND expires>?",
            (digest(body.code), int(time.time())),
        ).fetchone()
        if not r:
            raise LookupError("Invitation unavailable.")
        if r["owner"] == uid:
            raise HTTPException(
                403, "The experiment owner cannot act as the independent listener."
            )
        if r["reviewer"] and r["reviewer"] != uid:
            raise LookupError("Invitation unavailable.")
        c.execute("UPDATE listening_invites SET reviewer=? WHERE id=?", (uid, r["id"]))
        return {"review_id": r["id"]}


def reviewer_invite(c, uid, iid):
    r = c.execute(
        "SELECT * FROM listening_invites WHERE id=? AND reviewer=? AND revoked=0 AND expires>?",
        (iid, uid, int(time.time())),
    ).fetchone()
    if not r:
        raise LookupError("Review unavailable.")
    return r


@router.get("/listening/{iid}")
def listening(iid: str, request: Request, user=User):
    db = request.app.state.db
    with db.connect() as c:
        r = reviewer_invite(c, user["id"], iid)
        trials = c.execute(
            "SELECT id,sequence,heard,judgment FROM listening_trials WHERE invite=? ORDER BY sequence",
            (iid,),
        ).fetchall()
        reveal = all(t["heard"] is not None for t in trials)
        records = [
            {
                "id": t["id"],
                "label": f"Clip {t['sequence']}",
                "heard": t["heard"],
                "judgment": t["judgment"],
            }
            for t in trials
        ]
        if reveal:
            row = owned_pair(c, r["owner"], r["experiment"])
            pair = json.loads(row["input"])
            expected = [a.model_dump(mode="json") for a in assertions(pair)]
            for item in records:
                run = c.execute(
                    "SELECT r.role FROM research_runs r JOIN listening_trials t ON t.run_id=r.id WHERE t.id=?",
                    (item["id"],),
                ).fetchone()
                item.update(
                    {
                        "role": run["role"],
                        "script": pair[run["role"]],
                        "expected": expected,
                    }
                )
    return {
        "review_id": iid,
        "revealed": reveal,
        "trials": records,
        "scope": "Record verbatim what you heard before reveal. Do not open the owner's experiment.",
    }


@router.get("/listening/{iid}/{tid}/wav")
def listen_wav(iid: str, tid: str, request: Request, user=User):
    db = request.app.state.db
    with db.connect(write=True) as c:
        r = reviewer_invite(c, user["id"], iid)
        row = c.execute(
            "SELECT a.wav,a.digest FROM listening_trials t JOIN research_runs rr ON rr.id=t.run_id JOIN audio a ON a.id=rr.sample_id AND a.owner=rr.owner WHERE t.id=? AND t.invite=? AND rr.owner=?",
            (tid, iid, r["owner"]),
        ).fetchone()
        if not row:
            raise LookupError("Clip unavailable.")
        raw = bytes(row["wav"])
        if digest(raw) != row["digest"]:
            raise HTTPException(409, "Audio integrity check failed.")
        c.execute(
            "UPDATE listening_trials SET served_at=coalesce(served_at,?) WHERE invite=? AND id=?",
            (now(), iid, tid),
        )
    return Response(raw, media_type="audio/wav")


class Heard(BaseModel):
    heard: str = Field(min_length=1, max_length=1000)
    listened: Literal[True]


@router.post("/listening/{iid}/{tid}/heard")
def heard(iid: str, tid: str, body: Heard, request: Request, user=User):
    if not body.heard.strip():
        raise ValueError(
            "Enter what you heard; use an explicit unclear statement when needed."
        )
    with request.app.state.db.connect(write=True) as c:
        reviewer_invite(c, user["id"], iid)
        t = c.execute(
            "SELECT heard,served_at FROM listening_trials WHERE invite=? AND id=?",
            (iid, tid),
        ).fetchone()
        if not t:
            raise LookupError("Clip unavailable.")
        if not t["served_at"]:
            raise HTTPException(
                409, "Open the actual audio before recording a listening statement."
            )
        if t["heard"] is not None:
            raise HTTPException(409, "Blind listening statement is already locked.")
        c.execute(
            "UPDATE listening_trials SET heard=?,heard_at=? WHERE invite=? AND id=?",
            (body.heard.strip(), now(), iid, tid),
        )
    return {"saved": True}


class Judgment(BaseModel):
    judgment: Literal[
        "human_verified_pass", "human_confirmed_speech_failure", "unresolved_evaluation"
    ]
    independent: Literal[True]


@router.post("/listening/{iid}/{tid}/judgment")
def judgment(iid: str, tid: str, body: Judgment, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        r = reviewer_invite(c, user["id"], iid)
        if c.execute(
            "SELECT count(*) FROM listening_trials WHERE invite=? AND heard IS NULL",
            (iid,),
        ).fetchone()[0]:
            raise HTTPException(
                409,
                "Record both blind listening statements before the expected text is revealed.",
            )
        pair = json.loads(owned_pair(c, r["owner"], r["experiment"])["input"])
        if not assertions(pair) and body.judgment != "unresolved_evaluation":
            raise HTTPException(
                400,
                "No typed assertion: only descriptive/unresolved judgment is allowed.",
            )
        t = c.execute(
            "SELECT judgment FROM listening_trials WHERE invite=? AND id=?", (iid, tid)
        ).fetchone()
        if not t:
            raise LookupError("Clip unavailable.")
        if t["judgment"]:
            raise HTTPException(409, "Judgment already recorded.")
        c.execute(
            "UPDATE listening_trials SET judgment=?,judged_at=? WHERE invite=? AND id=?",
            (body.judgment, now(), iid, tid),
        )
    return {"saved": True}


@router.post("/pairs/{eid}/repeat")
def repeat(eid: str, request: Request, user=User):
    db = request.app.state.db
    uid = user["id"]
    with db.connect(write=True) as c:
        root = owned_pair(c, uid, eid)
        if c.execute(
            "SELECT 1 FROM confirmation_links WHERE experiment=?", (eid,)
        ).fetchone():
            raise HTTPException(
                400, "Create confirmation repeats from the original screening pair."
            )
        original_summary = summary(c, eid)
        if original_summary["identical_clip_digests"] and original_summary[
            "matched_outcome"
        ] in ("B", "C"):
            raise HTTPException(
                409,
                "Identical audio with conflicting judgments must be reconciled before confirmation.",
            )
        if original_summary["matched_outcome"] != "B":
            raise HTTPException(
                409,
                "Confirmation follows human-resolved baseline pass and variant failure.",
            )
        # A recorded B alone may be inconsistent with the underlying bytes,
        # draft review or written-invariant checks. No new repeat for such a case.
        from .debugger import paired_evidence

        if paired_evidence(c, uid, root)["eligible_matched_outcome"] != "B":
            raise HTTPException(
                409,
                "Original pair is not eligible for byte-verified confirmation; inspect the debugger case.",
            )
        runs = run_rows(c, eid)
        if len(runs) != 2 or len({r["settings_digest"] for r in runs}) != 1:
            raise ValueError("Original pair incomplete.")
        idx = c.execute(
            "SELECT coalesce(max(idx),0)+1 FROM confirmation_links WHERE root=?", (eid,)
        ).fetchone()[0]
        if idx > 5:
            raise HTTPException(409, "Five confirmation drafts already exist.")
        if (
            c.execute(
                "SELECT count(*) FROM experiments WHERE owner=?", (uid,)
            ).fetchone()[0]
            >= 200
        ):
            raise ValueError("Experiment limit reached.")
        rid = ident()
        pair = json.loads(root["input"])
        report = json.loads(root["report"])
        report = {
            k: v
            for k, v in report.items()
            if k not in ("results", "review_attestation", "execution_state")
        }
        report.update(
            {
                "id": rid,
                "title": f"Confirmation repeat {idx} of 5",
                "status": "Pilot",
                "verificationStatus": "Unverified",
                "timestamp": now(),
                "summary": "Fresh controlled repeat draft. No provider request made; independent review and free-credit authorization required.",
            }
        )
        c.execute(
            "INSERT INTO experiments VALUES(?,?,?,?,?,?)",
            (rid, uid, "pair", dumps(report), dumps(pair), now()),
        )
        c.execute("INSERT INTO confirmation_links VALUES(?,?,?)", (rid, eid, idx))
    return report


def evidence_summary(db, owner):
    """Private report: separate recorded judgments from byte-verified eligible pairs."""
    from .debugger import diagnose_pair

    with db.connect() as c:
        c.execute("BEGIN")
        roots = c.execute(
            "SELECT e.id FROM experiments e WHERE e.owner=? AND e.kind='pair' AND e.id NOT IN (SELECT experiment FROM confirmation_links) ORDER BY e.created",
            (owner,),
        ).fetchall()
        groups = []
        for row in roots:
            eid = row["id"]
            diagnostic = diagnose_pair(c, owner, eid)
            repeated = diagnostic["confirmation"]
            repeats = [
                {
                    "experiment_id": run["experiment_id"],
                    "index": run["index"],
                    **debugger_listening(
                        c, run["experiment_id"], run["eligible_outcome"]
                    ),
                }
                for run in repeated["runs"]
            ]
            groups.append(
                {
                    "screening_id": eid,
                    "screening": debugger_listening(
                        c, eid, diagnostic["pair"]["eligible_matched_outcome"]
                    ),
                    "confirmation_count": repeated["repeat_count"],
                    "confirmation_outcomes": repeated["outcomes"],
                    "baseline_failures": repeated["baseline_failures"],
                    "variant_failures": repeated["variant_failures"],
                    "threshold_reached": repeated["threshold_reached"],
                    "repeats": repeats,
                    "debugger_next_step": diagnostic["recommended_next_step"],
                }
            )
    return {
        "groups": groups,
        "scope": "Only byte-verified, eligible and independently attested matched pairs. Recorded raw judgments remain separate. Fresh confirmation pairs are separate from screening; no significance or population claim.",
    }


class ConfirmAccess(BaseModel):
    confirm: Literal[True]


@router.post("/pairs/{eid}/revoke-invite")
def revoke(eid: str, body: ConfirmAccess, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        owned_pair(c, user["id"], eid)
        if not c.execute(
            "UPDATE listening_invites SET revoked=1 WHERE experiment=? AND owner=? AND revoked=0",
            (eid, user["id"]),
        ).rowcount:
            raise LookupError("Active invitation unavailable.")
    return {
        "revoked": True,
        "scope": "Reviewer clip access revoked; previously recorded statements remain evidence.",
    }


@router.post("/pairs/{eid}/extend-invite")
def extend(eid: str, body: ConfirmAccess, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        owned_pair(c, user["id"], eid)
        if not c.execute(
            "UPDATE listening_invites SET expires=? WHERE experiment=? AND owner=? AND revoked=0 AND reviewer IS NOT NULL",
            (int(time.time()) + 86400, eid, user["id"]),
        ).rowcount:
            raise LookupError("Claimed invitation unavailable.")
    return {"extended_hours": 24}
