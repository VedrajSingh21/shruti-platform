"""Authenticated private Speech Atlas endpoints."""
import json
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response

from ..auth import require_user
from ..foundation.contracts import Id
from . import service as s
from .contracts import Create, Update, FileBatch
from .resources import search

router=APIRouter(prefix="/api/v1/hub",tags=["Speech Atlas"])
User=Depends(require_user)


@router.get("/resources")
@router.get("/search")
def resources(request:Request,user=User,q:str=Query("",max_length=180),resource_type:str=Query("",max_length=80),language:str=Query("",max_length=35),speech_type:str=Query("",max_length=80),license:str=Query("",max_length=100),tag:str=Query("",max_length=80),project_id:Id|None=None,workspace_id:Id|None=None,start_date:date|None=None,end_date:date|None=None,limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0,le=10000)):
    with request.app.state.db.connect() as c:
        return search(c,user["id"],request.app.state.settings,q=q,resource_type=resource_type,language=language,speech_type=speech_type,license=license,tag=tag,project_id=project_id,workspace_id=workspace_id,start_date=str(start_date or ""),end_date=str(end_date or ""),limit=limit,offset=offset)


@router.post("/datasets",status_code=201)
def create(body:Create,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.create(c,user["id"],body)


@router.get("/datasets/{did}")
def detail(did:Id,request:Request,user=User):
    with request.app.state.db.connect() as c:
        return s.detail(c,s.dataset(c,user["id"],did))


@router.patch("/datasets/{did}")
def update(did:Id,body:Update,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.update(c,user["id"],did,body)


@router.post("/datasets/{did}/files")
def attach(did:Id,body:FileBatch,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.add(c,user["id"],s.dataset(c,user["id"],did),body)


@router.post("/datasets/{did}/metadata")
async def import_metadata(did:Id,request:Request,file:UploadFile=File(...),user=User):
    with request.app.state.db.connect() as c:
        s.dataset(c,user["id"],did)
    try:
        content=await file.read(s.MAX_METADATA_BYTES+1)
        batch=s.parse_file(content,file.filename or "")
    finally:
        await file.close()
    with request.app.state.db.connect(write=True) as c:
        return s.add(c,user["id"],s.dataset(c,user["id"],did),batch)


@router.delete("/datasets/{did}/files/{aid}")
def remove(did:Id,aid:Id,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        row=s.dataset(c,user["id"],did)
        c.execute("DELETE FROM atlas_dataset_files WHERE dataset_id=? AND asset_id=?",(did,aid))
        c.execute("UPDATE atlas_datasets SET updated=? WHERE id=?",(s.now(),did))
        return s.detail(c,row)


@router.post("/datasets/{did}/validate")
def validate(did:Id,request:Request,user=User):
    with request.app.state.db.connect() as c:
        return s.build_manifest(c,s.dataset(c,user["id"],did),True)


@router.post("/datasets/{did}/versions",status_code=201)
def snapshot(did:Id,request:Request,user=User):
    with request.app.state.db.connect(write=True) as c:
        return s.snapshot(c,s.dataset(c,user["id"],did))


@router.get("/datasets/{did}/versions/{number}")
def saved(did:Id,number:int,request:Request,user=User):
    with request.app.state.db.connect() as c:
        return s.saved(c,s.dataset(c,user["id"],did),number)


@router.get("/datasets/{did}/compare")
def compare(did:Id,request:Request,from_version:int=Query(...,ge=1),to_version:int=Query(...,ge=1),user=User):
    with request.app.state.db.connect() as c:
        return s.diff(c,s.dataset(c,user["id"],did),from_version,to_version)


@router.get("/datasets/{did}/export")
def export(did:Id,request:Request,version:int=Query(...,ge=1),user=User):
    with request.app.state.db.connect() as c:
        doc=s.saved(c,s.dataset(c,user["id"],did),version)
        raw=json.dumps(doc,ensure_ascii=False,indent=2)
        if len(raw.encode())>8*1024*1024:
            raise HTTPException(413,"Dataset manifest exceeds export size limit.")
        return Response(raw,media_type="application/json",headers={"Content-Disposition":f'attachment; filename="atlas-{did}-v{version}.json"',"Cache-Control":"no-store"})


@router.get("/datasets/{did}/files/{aid}/transcripts")
def transcript_choices(did:Id,aid:Id,request:Request,user=User):
    with request.app.state.db.connect() as c:
        row=s.dataset(c,user["id"],did)
        s.owned(c,user["id"],aid,row["workspace"])
        return {"items":[dict(r) for r in c.execute(
            """SELECT t.id,t.current_version,v.title,r.source_asset asset_id
            FROM transcripts t JOIN transcription_requests r ON r.id=t.request
            JOIN transcript_versions v ON v.transcript=t.id AND v.version=t.current_version
            WHERE t.owner=? AND t.workspace=? AND r.source_asset=? ORDER BY t.updated DESC,t.id LIMIT 100""",
            (user["id"],row["workspace"],aid))]}
