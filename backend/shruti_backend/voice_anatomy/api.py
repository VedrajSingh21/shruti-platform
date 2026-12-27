"""Private versioned Voice Anatomy measurement API."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from ..auth import require_user
from ..db import digest
from . import service

router = APIRouter(prefix="/api/v1/anatomy", tags=["voice anatomy"])
User = Depends(require_user)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AnalysisRequest(Strict):
    asset_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    transcript_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    transcript_version: int | None = Field(default=None, ge=1)


class Annotation(Strict):
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    kind: Literal["note", "breath_confirmed", "breath_rejected"] = "note"
    note: str = Field(min_length=1, max_length=1200)
    event_id: str | None = Field(default=None, max_length=100)
    listened_confirmed: bool = False


class Experiment(Strict):
    title: str = Field(min_length=1, max_length=100)


def db(request):
    return request.app.state.db


@router.post("/analyze")
def analyze(body: AnalysisRequest, request: Request, user=User):
    return service.analyze_asset(
        db(request),
        request.app.state.settings,
        user["id"],
        body.asset_id,
        body.transcript_id,
        body.transcript_version,
    )


@router.get("/analyses")
def analyses(request: Request, asset_id: str | None = None, user=User):
    with db(request).connect() as c:
        rows = c.execute(
            """SELECT id,asset AS asset_id,asset_checksum,algorithm_version,status,error,created,completed FROM voice_analyses
                       WHERE owner=? AND (? IS NULL OR asset=?) ORDER BY created DESC,id LIMIT 120""",
            (user["id"], asset_id, asset_id),
        )
        return {"items": [dict(r) for r in rows]}


@router.get("/analyses/{aid}")
def detail(aid: str, request: Request, user=User):
    return service.get_analysis(db(request), user["id"], aid)


@router.get("/analyses/{aid}/waveform")
def waveform(
    aid: str,
    request: Request,
    user=User,
    start_ms: int | None = Query(default=None, ge=0),
    end_ms: int | None = Query(default=None, gt=0),
):
    if start_ms is not None or end_ms is not None:
        if start_ms is None or end_ms is None:
            raise HTTPException(422, "Supply both zoom window bounds.")
        return {
            "waveform": service.waveform_window(
                db(request), user["id"], aid, start_ms, end_ms
            ),
            "start_ms": start_ms,
            "end_ms": end_ms,
        }
    data = detail(aid, request, user)
    return {"waveform": data["waveform"], "duration_ms": data["summary"]["duration_ms"]}


@router.get("/analyses/{aid}/spectrogram")
def spectrogram(aid: str, request: Request, user=User):
    data = detail(aid, request, user)
    return {
        "spectrogram": data["spectrogram"],
        "mel_spectrogram": data["mel_spectrogram"],
    }


@router.get("/analyses/{aid}/pitch")
def pitch(aid: str, request: Request, user=User):
    data = detail(aid, request, user)
    return {"pitch": data["pitch"], "energy": data["energy"]}


@router.get("/analyses/{aid}/events")
def events(aid: str, request: Request, user=User):
    data = detail(aid, request, user)
    return {"events": data["events"], "annotations": data["annotations"]}


@router.post("/analyses/{aid}/annotations", status_code=201)
def annotation(aid: str, body: Annotation, request: Request, user=User):
    return service.annotate(
        db(request),
        user["id"],
        aid,
        body.start_ms,
        body.end_ms,
        body.kind,
        body.note,
        body.event_id,
        body.listened_confirmed,
    )


@router.get("/analyses/{aid}/region")
def region(
    aid: str,
    request: Request,
    start_ms: int = Query(ge=0),
    end_ms: int = Query(gt=0),
    user=User,
):
    raw = service.region_export(db(request), user["id"], aid, start_ms, end_ms)
    return Response(
        raw,
        media_type="audio/wav",
        headers={
            "Content-Disposition": f'attachment; filename="anatomy-region-{start_ms}-{end_ms}.wav"',
            "X-Content-Sha256": digest(raw),
            "X-Analysis-Representation": "16kHz mono derived analysis copy; original unchanged",
            "Cache-Control": "no-store",
        },
    )


@router.post("/analyses/{aid}/experiment", status_code=201)
def experiment(aid: str, body: Experiment, request: Request, user=User):
    return service.save_experiment(
        db(request), user["id"], aid, body.title.strip() or "Acoustic measurements"
    )
