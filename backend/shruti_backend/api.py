"""Authenticated API surface, isolated per-user recordings and experiments."""

import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .audio import (
    MAX_BYTES,
    avg,
    get_audio,
    list_audio,
    measure,
    reviewed_breaths,
    store_audio,
    verified_recording,
)
from .auth import require_user
from .catalog import BENCHMARKS, CASES, case_assertions, cases, models
from .comparison import compare_audio
from .db import digest, dumps, ident, now
from .foundation.schema import SCHEMA_VERSION
from .voice_profiles.contracts import Create as ReferenceProfileCreate
from .normalize import screen
from .stress import analyze_series

router = APIRouter(prefix="/api/v1")
User = Depends(require_user)


class DatasetInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    language: str = Field(min_length=2, max_length=32)
    license: str = Field(min_length=1, max_length=200)
    category: Literal[
        "Indian-language speech",
        "Human speech",
        "AI-generated speech",
        "Code-mixed speech",
        "Breath annotations",
        "Number and currency pronunciation",
    ] = "Indian-language speech"


class ProfileInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    sample_ids: list[str] = Field(min_length=1, max_length=32)
    recording_condition: str = Field(default="Not specified", max_length=300)


class CompareInput(BaseModel):
    left_id: str
    right_id: str
    notes: str = Field(default="", max_length=1500)
    ratings: dict[str, int] = Field(default_factory=dict)
    listened: bool = False


class PairInput(BaseModel):
    baseline: str = Field(min_length=1, max_length=500)
    variant: str = Field(min_length=1, max_length=500)
    language: str = Field(default="hi-IN", max_length=20)
    expression: str = Field(default="neutral", max_length=20)
    pace: float = Field(default=1, ge=0.75, le=1.35)
    model: Literal["sarvam-latest"] = "sarvam-latest"
    case_id: str | None = Field(default=None, max_length=40)


class ReviewInput(BaseModel):
    region_id: str
    status: Literal["verified_breath", "verified_pause", "rejected_silence"]
    listened: Literal[True]


class SuiteInput(BaseModel):
    benchmark_slug: Literal["indian-speech-v1"] = "indian-speech-v1"


class TextInput(BaseModel):
    case_id: str
    transcript: str = Field(min_length=1, max_length=500)
    fictional: Literal[True]


class ConfirmDelete(BaseModel):
    confirm: Literal[True]


class SeriesInput(BaseModel):
    sample_ids: list[str] = Field(min_length=2, max_length=32)


def data(request):
    return request.app.state.db


def dataset_rows(db, owner):
    with db.connect() as c:
        rows = c.execute(
            "SELECT * FROM datasets WHERE owner=? ORDER BY created DESC", (owner,)
        ).fetchall()
        result = []
        for d in rows:
            aud = [
                json.loads(r["report"])
                for r in c.execute(
                    "SELECT report FROM audio WHERE owner=? AND dataset=?",
                    (owner, d["id"]),
                )
            ]
            sr = aud[0]["sampleRateHz"] if aud else 0
            result.append(
                {
                    "id": d["id"],
                    "name": d["name"],
                    "category": d["category"],
                    "language": d["language"],
                    "version": f"v{d['version']}",
                    "license": d["license"],
                    "consentVerified": False,
                    "visibility": "Private",
                    "samples": len(aud),
                    "totalDurationSec": round(
                        sum(a["durationMs"] for a in aud) / 1000, 2
                    ),
                    "sampleRateHz": sr,
                    "format": "WAV",
                    "validationIssues": {
                        "missingTranscripts": sum(not a["transcript"] for a in aud),
                        "clippingFiles": sum(
                            a["metrics"]["clippingEvents"] > 0 for a in aud
                        ),
                        "sampleRateMismatches": sum(
                            a["sampleRateHz"] != sr for a in aud
                        ),
                        "duplicateChecksums": len(aud)
                        - len({a["checksumSha256"] for a in aud}),
                    },
                    "updatedAt": d["created"],
                }
            )
        return result


def records(db, owner, table):
    if table not in ("profiles", "experiments"):
        raise ValueError("Invalid resource")
    with db.connect() as c:
        result = []
        for row in c.execute(
            f"SELECT report FROM {table} WHERE owner=? ORDER BY created DESC,id",
            (owner,),
        ):
            report = json.loads(row["report"])
            if table == "experiments":
                # Render actual listening state, never rely on pre-populated fixture claims.
                from .research import summary

                kind = c.execute(
                    "SELECT kind FROM experiments WHERE owner=? AND id=?",
                    (owner, report["id"]),
                ).fetchone()[0]
                if kind == "pair":
                    report["research"] = summary(c, report["id"])
                    observations = report["research"]["observations"]
                    if report["research"]["matched_outcome"] != "unresolved":
                        report["verificationStatus"] = "Verified"
                        report["status"] = "Completed"
                        report["summary"] = (
                            "Separate reviewer submitted both locked listening judgments. Matched outcome: "
                            + report["research"]["matched_outcome"]
                            + " (attested; not a population claim)."
                        )
                    elif observations:
                        report["verificationStatus"] = "Partial Review"
            result.append(report)
        return result


def experiment(db, owner, kind, title, summary, payload, **extra):
    eid = ident()
    record = {
        "id": eid,
        "title": title,
        "pillar": "Comparison Lab"
        if kind in ("comparison", "profile_comparison")
        else "Voice Stress Lab",
        "model": extra.pop("model", "Local DSP"),
        "voice": "Not specified",
        "language": extra.pop("language", "und"),
        "datasetVersion": "Private recordings",
        "benchmarkVersion": "v1",
        "status": "Pilot",
        "verificationStatus": "Unverified",
        "timestamp": now(),
        "summary": summary,
        "checksum": "sha256:" + digest(dumps(payload)),
        **extra,
    }
    with db.connect(write=True) as c:
        if (
            c.execute(
                "SELECT count(*) FROM experiments WHERE owner=?", (owner,)
            ).fetchone()[0]
            >= 200
        ):
            raise ValueError("Experiment limit reached.")
        c.execute(
            "INSERT INTO experiments VALUES(?,?,?,?,?,?)",
            (eid, owner, kind, dumps(record), dumps(payload), now()),
        )
    return record


@router.get("/health")
def health():
    return {"status": "ok", "version": str(SCHEMA_VERSION), "providerCalls": "disabled by default"}


@router.get("/catalog")
def catalog():
    return {"benchmarks": BENCHMARKS, "models": models(), "cases": cases()}


@router.get("/workspace")
def workspace(request: Request, user=User):
    db = data(request)
    uid = user["id"]
    return {
        "datasets": dataset_rows(db, uid),
        "profiles": records(db, uid, "profiles"),
        "experiments": records(db, uid, "experiments"),
        "samples": [
            {
                k: r[k]
                for k in (
                    "id",
                    "title",
                    "durationMs",
                    "checksumSha256",
                    "sourceType",
                    "language",
                )
            }
            for r in list_audio(db, uid)
        ],
        "benchmarks": BENCHMARKS,
        "models": models(),
        "cases": cases(),
    }


@router.get("/datasets")
def datasets(request: Request, user=User):
    return dataset_rows(data(request), user["id"])


@router.post("/datasets")
def create_dataset(body: DatasetInput, request: Request, user=User):
    if not body.name.strip() or not body.license.strip():
        raise ValueError("Dataset name and license note are required.")
    uid = user["id"]
    with data(request).connect(write=True) as c:
        if (
            c.execute("SELECT count(*) FROM datasets WHERE owner=?", (uid,)).fetchone()[
                0
            ]
            >= 100
        ):
            raise ValueError("Dataset limit reached.")
        try:
            c.execute(
                "INSERT INTO datasets(id,owner,name,category,language,license,created) VALUES(?,?,?,?,?,?,?)",
                (
                    ident(),
                    uid,
                    body.name.strip(),
                    body.category,
                    body.language,
                    body.license,
                    now(),
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Dataset name already exists.") from None
    return dataset_rows(data(request), uid)


@router.post("/anatomy/inspect")
def inspect(
    request: Request,
    file: UploadFile = File(...),
    rights_confirmed: bool = Form(False),
    dataset_id: str | None = Form(None),
    language: str = Form("und"),
    transcript: str = Form(""),
    source_type: Literal["uploaded", "human_reference", "ai_generated"] = Form(
        "uploaded"
    ),
    user=User,
):
    if not rights_confirmed:
        raise HTTPException(
            400, "Confirm you have permission to store this recording privately."
        )
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or len(transcript) > 5000 or len(language) > 32:
        raise ValueError("Input exceeds allowed size.")
    report, measurement = measure(
        raw, (file.filename or "Recording")[:100], language, transcript, source_type
    )
    return store_audio(data(request), user["id"], raw, report, measurement, dataset_id)


@router.get("/anatomy/samples")
def samples(request: Request, user=User):
    return [
        {
            k: r[k]
            for k in (
                "id",
                "title",
                "durationMs",
                "checksumSha256",
                "sourceType",
                "language",
            )
        }
        for r in list_audio(data(request), user["id"])
    ]


@router.get("/anatomy/samples/{sid}")
def sample(sid: str, request: Request, user=User):
    return get_audio(data(request), user["id"], sid)[0]


@router.get("/anatomy/samples/{sid}/wav")
def wav(sid: str, request: Request, user=User):
    return Response(
        get_audio(data(request), user["id"], sid, raw=True), media_type="audio/wav"
    )


@router.post("/anatomy/samples/{sid}/review")
def review(sid: str, body: ReviewInput, request: Request, user=User):
    db = data(request)
    uid = user["id"]
    with db.connect(write=True) as c:
        row = c.execute(
            "SELECT report,digest,wav FROM audio WHERE owner=? AND id=?", (uid, sid)
        ).fetchone()
        if not row:
            raise LookupError("Recording not found.")
        report,_=verified_recording(row)
        region = next((r for r in report["regions"] if r["id"] == body.region_id), None)
        if not region:
            raise LookupError("Region not found.")
        if body.status == "verified_breath" and region["type"] != "candidate_breath":
            raise ValueError("Choose a candidate breath.")
        if body.status == "verified_pause" and region["type"] != "pause":
            raise ValueError("Choose a pause.")
        region["verification"] = body.status
        c.execute(
            "INSERT INTO reviews VALUES(?,?,?,?,?,?)",
            (ident(), uid, sid, body.region_id, body.status, now()),
        )
        c.execute(
            "UPDATE audio SET report=? WHERE owner=? AND id=?",
            (dumps(report), uid, sid),
        )
    return report


@router.get("/profiles")
def profiles(request: Request, user=User, kind: Literal["legacy", "reference"]="legacy"):
    if kind == "reference":
        from .voice_profiles.service import list_profiles
        with data(request).connect() as c:
            return list_profiles(c,user["id"])
    return records(data(request), user["id"], "profiles")


@router.post("/profiles")
def profile(body: ProfileInput | ReferenceProfileCreate, request: Request, user=User):
    db = data(request)
    uid = user["id"]
    if isinstance(body, ReferenceProfileCreate):
        from .voice_profiles.service import create_profile
        with db.connect(write=True) as c:
            return create_profile(c,uid,body)
    if len(set(body.sample_ids)) != len(body.sample_ids):
        raise ValueError("Choose distinct recordings.")
    aud = [get_audio(db, uid, i)[0] for i in body.sample_ids]
    if len({a["checksumSha256"] for a in aud}) != len(aud):
        raise ValueError("Duplicate audio cannot inflate a profile.")

    def metric(k):
        return avg([a["metrics"][k] for a in aud if a["metrics"][k] is not None])

    ranges = [
        a["metrics"]["pitchRangeHz"]
        for a in aud
        if a["metrics"]["pitchRangeHz"][0] is not None
    ]
    p = {
        "id": ident(),
        "name": body.name,
        "sourceType": "Human Reference"
        if all(a["sourceType"] == "human_reference" for a in aud)
        else "Measured Reference",
        "language": aud[0]["language"]
        if len({a["language"] for a in aud}) == 1
        else "mixed",
        "version": "v1",
        "sampleCount": len(aud),
        "pitchMeanHz": metric("pitchMeanHz"),
        "pitchRangeHz": [min(r[0] for r in ranges), max(r[1] for r in ranges)]
        if ranges
        else [None, None],
        "speakingRateSps": None,
        "meanBreathMs": metric("meanBreathMs"),
        "breathIntensityStdDb": metric("breathIntensityStdDb"),
        "meanPauseMs": metric("meanPauseMs"),
        "speechToSilenceRatio": metric("speechToSilenceRatio"),
        "recordingCondition": body.recording_condition,
        "analysisVersion": "acoustics-v1",
        "sampleIds": body.sample_ids,
        "scope": "Unweighted per-recording measured reference; candidate breaths, not a voice clone.",
    }
    with db.connect(write=True) as c:
        if (
            c.execute("SELECT count(*) FROM profiles WHERE owner=?", (uid,)).fetchone()[
                0
            ]
            >= 100
        ):
            raise ValueError("Profile limit reached.")
        c.execute(
            "INSERT INTO profiles VALUES(?,?,?,?)", (p["id"], uid, dumps(p), now())
        )
    return p


@router.post("/comparison")
def comparison(body: CompareInput, request: Request, user=User):
    db = data(request)
    uid = user["id"]
    if body.left_id == body.right_id:
        raise ValueError("Select distinct recordings.")
    a, ma = get_audio(db, uid, body.left_id)
    b, mb = get_audio(db, uid, body.right_id)
    if a["checksumSha256"] == b["checksumSha256"]:
        raise ValueError("Choose different recordings.")
    if body.ratings and (
        not body.listened
        or set(body.ratings)
        != {"naturalness", "pronunciation", "rhythm", "breathing", "pauses"}
        or any(not 1 <= x <= 5 for x in body.ratings.values())
    ):
        raise ValueError(
            "Actual listening confirmation and ratings from 1–5 are required."
        )
    report = compare_audio(
        ma,
        mb,
        left_annotations=reviewed_breaths(a),
        right_annotations=reviewed_breaths(b),
        left_label=a["title"],
        right_label=b["title"],
        context={
            "left_sha256": a["checksumSha256"],
            "right_sha256": b["checksumSha256"],
        },
    )
    payload = {
        "left_id": body.left_id,
        "right_id": body.right_id,
        "comparison": report,
        "listener": uid if body.listened else None,
        "ratings": body.ratings,
        "notes": body.notes,
    }
    return experiment(
        db,
        uid,
        "comparison",
        "Recording comparison",
        "Measured differences; subjective ratings separate from acoustic evidence.",
        payload,
        comparison=report,
    )


@router.post("/stress")
def stress(body: SeriesInput, request: Request, user=User):
    db = data(request)
    uid = user["id"]
    if len(set(body.sample_ids)) != len(body.sample_ids):
        raise ValueError("Choose distinct recordings.")
    items = []
    for i in body.sample_ids:
        a, m = get_audio(db, uid, i)
        items.append(
            {
                "id": i,
                "source": {"human_reference": "human", "ai_generated": "synthetic"}.get(
                    a["sourceType"], "unknown"
                ),
                "sha256": a["checksumSha256"],
                "name": a["title"],
                "analysis": m,
                "annotations": reviewed_breaths(a),
            }
        )
    report = analyze_series(items, name="Repeated recording analysis")
    return experiment(
        db,
        uid,
        "series",
        "Repeated recording analysis",
        "Descriptive measured variation across selected recordings.",
        report,
        series=report,
    )


@router.post("/benchmarks/run")
def benchmark(body: SuiteInput, request: Request, user=User):
    return experiment(
        data(request),
        user["id"],
        "benchmark",
        "Indian speech reliability draft",
        "Draft benchmark prepared; no provider requests or human results.",
        {"suite": body.benchmark_slug, "cases": cases()},
    )


@router.post("/benchmarks/screen")
def screen_text(body: TextInput, request: Request, user=User):
    case = next((c for c in CASES if c["id"] == body.case_id), None)
    if case is None:
        raise LookupError("Case not found.")
    result = screen(body.transcript, case_assertions(case)).model_dump(mode="json")
    return experiment(
        data(request),
        user["id"],
        "text_screen",
        "Written transcript screen",
        "Automated written check only; not actual speech evidence.",
        {"case_id": body.case_id, "result": result},
        screen=result,
    )


@router.post("/tts/generate")
def pair(body: PairInput, request: Request, user=User):
    if (
        not body.baseline.strip()
        or not body.variant.strip()
        or body.baseline.strip() == body.variant.strip()
    ):
        raise ValueError("Baseline and variant must be distinct nonempty text.")
    payload = body.model_dump()
    if body.case_id:
        case = next((c for c in CASES if c["id"] == body.case_id), None)
        if case is None:
            raise LookupError("Benchmark case not found.")
        rules = case_assertions(case)
        payload["assertions"] = [a.model_dump(mode="json") for a in rules]
        # Draft input screen is conservative; independent text review remains mandatory.
        payload["script_screens"] = {
            k: screen(payload[k], rules).model_dump(mode="json")
            for k in ("baseline", "variant")
        }
    return experiment(
        data(request),
        user["id"],
        "pair",
        "Controlled speech pair draft",
        "Saved exact text and settings; no API call or synthesis. Independent review and explicit free-credit authorization required.",
        payload,
        model="Sarvam’s latest TTS model",
        language=body.language,
    )


@router.get("/experiments")
def experiments(request: Request, user=User):
    return records(data(request), user["id"], "experiments")


@router.get("/reports")
def reports(request: Request, user=User):
    db = data(request)
    uid = user["id"]
    from .controls import report as controls_report
    from .research import evidence_summary

    return {
        "generatedAt": now(),
        "scope": "Private workspace; drafts and automated checks are not human-verified speech evidence.",
        "datasets": dataset_rows(db, uid),
        "profiles": records(db, uid, "profiles"),
        "experiments": records(db, uid, "experiments"),
        "analyses": list_audio(db, uid),
        "researchEvidence": evidence_summary(db, uid),
        "asrControls": controls_report(request, user),
    }


@router.post("/datasets/{did}/delete")
def delete_dataset(did: str, body: ConfirmDelete, request: Request, user=User):
    db = data(request)
    uid = user["id"]
    with db.connect(write=True) as c:
        if not c.execute(
            "SELECT 1 FROM datasets WHERE owner=? AND id=?", (uid, did)
        ).fetchone():
            raise LookupError("Dataset not found.")
        if c.execute(
            "SELECT 1 FROM audio WHERE owner=? AND dataset=?", (uid, did)
        ).fetchone():
            raise ValueError("Delete or move the dataset recordings first.")
        c.execute("DELETE FROM datasets WHERE owner=? AND id=?", (uid, did))
    return {"deleted": True}


@router.post("/anatomy/samples/{sid}/delete")
def delete_sample(sid: str, body: ConfirmDelete, request: Request, user=User):
    db = data(request)
    uid = user["id"]
    with db.connect(write=True) as c:
        row = c.execute(
            "SELECT dataset FROM audio WHERE owner=? AND id=?", (uid, sid)
        ).fetchone()
        if not row:
            raise LookupError("Recording not found.")
        if c.execute(
            "SELECT 1 FROM research_runs WHERE owner=? AND sample_id=?", (uid, sid)
        ).fetchone():
            raise ValueError("Recording belongs to immutable provider evidence.")
        if c.execute("SELECT 1 FROM news_assets WHERE sample=? AND producer=?", (sid, uid)).fetchone():
            raise HTTPException(409, "Recording belongs to immutable editorial narration evidence.")
        if c.execute("SELECT 1 FROM library_legacy_bridge WHERE sample=? AND owner=?",(sid,uid)).fetchone():
            raise HTTPException(409,"Recording belongs to an Audio Library version.")
        # Preserve provenance of saved comparisons, profiles and provider records.
        for record in c.execute(
            "SELECT report FROM profiles WHERE owner=? UNION ALL SELECT report FROM experiments WHERE owner=? UNION ALL SELECT input FROM experiments WHERE owner=?",
            (uid, uid, uid),
        ):
            if sid in record["report"]:
                raise ValueError(
                    "Delete its referencing profile or experiment before deleting audio."
                )
        c.execute("DELETE FROM reviews WHERE owner=? AND audio_id=?", (uid, sid))
        c.execute("DELETE FROM audio WHERE owner=? AND id=?", (uid, sid))
        if row["dataset"]:
            c.execute(
                "UPDATE datasets SET version=version+1 WHERE owner=? AND id=?",
                (uid, row["dataset"]),
            )
    return {"deleted": True}


@router.get("/profiles/legacy/{pid}")
def legacy_profile(pid: str, request: Request, user=User):
    with data(request).connect() as c:
        row=c.execute("SELECT report FROM profiles WHERE id=? AND owner=?",(pid,user["id"])).fetchone()
        if not row:
            raise HTTPException(404,"Legacy profile not found.")
        return json.loads(row["report"])


@router.post("/profiles/{pid}/delete")
def delete_profile(pid: str, body: ConfirmDelete, request: Request, user=User):
    with data(request).connect(write=True) as c:
        if not c.execute(
            "DELETE FROM profiles WHERE owner=? AND id=?", (user["id"], pid)
        ).rowcount:
            raise LookupError("Profile not found.")
    return {"deleted": True}


@router.post("/experiments/{eid}/delete")
def delete_experiment(eid: str, body: ConfirmDelete, request: Request, user=User):
    with data(request).connect(write=True) as c:
        if c.execute(
            "SELECT 1 FROM confirmation_links WHERE root=? OR experiment=?", (eid, eid)
        ).fetchone():
            # No cross-user disclosure: linked root and repeats are always same owner.
            own = c.execute(
                "SELECT 1 FROM experiments WHERE id=? AND owner=?", (eid, user["id"])
            ).fetchone()
            if not own:
                raise LookupError("Experiment not found.")
            raise ValueError(
                "Confirmation drafts are retained with their research series."
            )
        # Reservation rows remain permanently so quota cannot be bypassed.
        if c.execute(
            "SELECT 1 FROM provider_reservations WHERE owner=? AND experiment=?",
            (user["id"], eid),
        ).fetchone():
            raise ValueError(
                "Provider evidence is retained; export or remove the whole private workspace only after research review."
            )
        if not c.execute(
            "DELETE FROM experiments WHERE owner=? AND id=?", (user["id"], eid)
        ).rowcount:
            raise LookupError("Experiment not found.")
    return {"deleted": True}
