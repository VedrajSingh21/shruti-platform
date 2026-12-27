"""Authenticated beta lab, with exact plan approval and bounded real evidence export."""
import hashlib
import json
import tempfile
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from ..audio_library import store
from ..auth import require_user
from ..db import dumps
from ..foundation.contracts import Id
from ..foundation.jobs import reserved_calls
from ..foundation.capabilities import registry
from . import acoustic, service as s
from .contracts import AcousticPair, Approval, Correction, CSVImport, Pilot, Plan, Review, StepApproval, Suite

router=APIRouter(prefix="/api/v1/beta-lab",tags=["Beta testing lab"])
User=Depends(require_user)


@router.get("/configuration")
def configuration(request:Request,user=User):
    settings=request.app.state.settings
    with request.app.state.db.connect() as c:
        return {"models":registry(settings)["speech_generation"]["models"],
                "remaining_local_request_slots":max(0,settings.foundation_call_cap-reserved_calls(c)),
                "live_enabled_for_account":s.foundation_ready(settings,user),
                "scope":"Local request slots are not credit estimates or balance."}


@router.get("/suites")
def suites(request:Request,user=User,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=10000)):
    with request.app.state.db.connect() as c:
        return {"items":[dict(r) for r in c.execute("SELECT id,title,workspace,checksum,created FROM beta_suites WHERE owner=? ORDER BY created DESC,id LIMIT ? OFFSET ?",(user["id"],limit,offset))]}


@router.post("/suites",status_code=201)
def create(body:Suite,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.create_suite(c,request.app.state.settings,user["id"],body)


@router.post("/suites/csv",status_code=201)
def csv_import(body:CSVImport,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.import_csv(c,request.app.state.settings,user["id"],body)


@router.post("/suites/pilot",status_code=201)
def pilot(body:Pilot,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.import_pilot(c,request.app.state.settings,user["id"],body)


@router.get("/suites/{sid}")
def detail(sid:Id,request:Request,user=User):
    with request.app.state.db.connect() as c:
        return s.suite_view(c,user["id"],sid)


@router.post("/suites/{sid}/plan",status_code=201)
def plan(sid:Id,body:Plan,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.plan_run(c,request.app.state.settings,user,sid,body)


@router.get("/runs/{rid}")
def run(rid:Id,request:Request,user=User):
    with request.app.state.db.connect() as c:
        return s.view(c,user["id"],rid)


@router.post("/runs/{rid}/approve")
def approve(rid:Id,body:Approval,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.approve(c,request.app.state.settings,user,rid,body)


@router.post("/runs/{rid}/advance")
def advance(rid:Id,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.advance(c,request.app.state.settings,user,rid)


@router.post("/runs/{rid}/step")
def step(rid:Id,body:StepApproval,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.advance(c,request.app.state.settings,user,rid,step=body)


@router.post("/runs/{rid}/cancel")
def cancel(rid:Id,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.cancel_run(c,user,rid)


@router.post("/runs/{rid}/trials/{tid}/review")
def review(rid:Id,tid:Id,body:Review,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.review(c,user,rid,tid,body)


@router.post("/runs/{rid}/correction",status_code=201)
def correction(rid:Id,body:Correction,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.corrected_suite(c,request.app.state.settings,user,rid,body)


@router.post("/runs/{rid}/acoustic", status_code=201)
def measure_pair(rid:Id,body:AcousticPair,request:Request,user=User):
    return acoustic.measure(request.app.state.db,request.app.state.settings,user["id"],rid,body)


@router.get("/runs/{rid}/acoustic")
def acoustic_pairs(rid:Id,request:Request,user=User):
    with request.app.state.db.connect() as c:
        return {"items":acoustic.list_for_run(c,user["id"],rid)}


def report_with_listening(c,uid,rid):
    from ..comparison_lab.blind import owner_history
    report=s.view(c,uid,rid)
    # Live human review history remains independent of the immutable acoustic
    # snapshot. Include current authorized judgments in explicit report exports.
    report["acoustic_listening"]=[{"acoustic_report_id":a["id"],"comparison_id":a["comparison_id"],
            "blind_sessions":owner_history(c,uid,a["comparison_id"])}
            for a in report["acoustic_reports"] if a["comparison_id"]]
    return report


@router.get("/runs/{rid}/report")
def report(rid:Id,request:Request,user=User):
    with request.app.state.db.connect() as c:
        return report_with_listening(c,user["id"],rid)


@router.get("/runs/{rid}/export")
def export(rid:Id,request:Request,user=User):
    # Complete or partial reports preserve real retained assets. The archive
    # is constructed in a temporary file rather than buffering audio in RAM.
    folder=tempfile.TemporaryDirectory(prefix="shruti-beta-export-")
    try:
        target=Path(folder.name)/"beta.zip"
        with request.app.state.db.connect() as c:
            report=report_with_listening(c,user["id"],rid)
            audio={}
            for t in report["trials"]:
                for part in t["generation_parts"]:
                    if part["audio_asset"] and part["audio_asset"] not in audio:
                        a=store.owned(c,user["id"],part["audio_asset"],report["workspace_id"])
                        store.verify_version(c,a)
                        if a["checksum"]!=part["audio_sha256"]:
                            raise HTTPException(409,"Generation segment integrity mismatch.")
                        audio[a["id"]]=a
                if t["audio_asset"] and t["audio_asset"] not in audio:
                    a=store.owned(c,user["id"],t["audio_asset"],report["workspace_id"])
                    store.verify_version(c,a)
                    if t["evidence"] and t["evidence"]["audio_sha256"]!=a["checksum"]:
                        raise HTTPException(409,"Trial evidence audio integrity mismatch.")
                    audio[a["id"]]=a
            if sum(a["size"] for a in audio.values())>100*1024*1024:
                raise HTTPException(413,"Selected run audio exceeds 100 MiB export limit; export JSON and audio links separately.")
            with zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED,compresslevel=3) as z:
                links={}
                for aid,a in audio.items():
                    # A canonical extension for each recognized actual MIME.
                    ext={"audio/wav":"wav","audio/x-wav":"wav","audio/mpeg":"mp3","audio/flac":"flac",
                         "audio/ogg":"ogg","audio/mp4":"m4a","video/mp4":"mp4","video/quicktime":"mov",
                         "audio/webm":"webm","video/webm":"webm","audio/aac":"aac"}.get(a["mime"],"bin")
                    name="audio/"+aid+"."+ext
                    path=Path(folder.name)/"asset"
                    store.materialize(c,a["original"],path)
                    z.write(path,name)
                    path.unlink()
                    links[aid]={"path":name,"mime":a["mime"],"sha256":a["checksum"]}
                for t in report["trials"]:
                    if t["evidence"]:
                        e=t["evidence"]
                        z.writestr("transcripts/"+t["id"]+".json",dumps(e["transcript_revision"]))
                encoded=json.dumps({**report,"audio_files":links},ensure_ascii=False,sort_keys=True).encode()
                if len(encoded)>20*1024*1024:
                    raise HTTPException(413,"Report metadata exceeds 20 MiB.")
                z.writestr("report.json",encoded)
                z.writestr("report.sha256",hashlib.sha256(encoded).hexdigest()+"  report.json\n")
        return FileResponse(target,media_type="application/zip",filename="beta-"+rid+".zip",
                            background=BackgroundTask(folder.cleanup),headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
    except Exception:
        folder.cleanup()
        raise
