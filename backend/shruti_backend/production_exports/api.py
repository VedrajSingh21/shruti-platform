"""Owner-only durable exports and private release package boundary."""
from fastapi import APIRouter, Depends, Request

from ..auth import require_user
from ..foundation.contracts import Id
from . import contracts as C
from . import service as S

router = APIRouter(prefix="/api/v1",tags=["production exports"])
User = Depends(require_user)


@router.post("/exports", status_code=201)
def create(body: C.Export, request: Request, user=User):
    return S.create_export(request.app.state.db,request.app.state.settings,user["id"],body)


@router.get("/exports")
def list_exports(request: Request,user=User):
    with request.app.state.db.connect() as c:
        return S.exports(c,user["id"])


@router.get("/exports/{eid}")
def detail(eid: Id,request: Request,user=User):
    with request.app.state.db.connect() as c:
        return S.export_detail(c,user["id"],eid)


@router.get("/exports/{eid}/download")
def download(eid: Id,request: Request,user=User):
    return S.download(request.app.state.db,user["id"],eid)


@router.post("/newsroom/stories/{sid}/production-release-plan")
def plan(sid: Id,body: C.ReleasePlan,request: Request,user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN")
        return S.release_plan(c,user["id"],sid,body.languages)


@router.get("/newsroom/stories/{sid}/production-releases")
def list_releases(sid: Id,request: Request,user=User):
    with request.app.state.db.connect() as c:
        return S.release_history(c,user["id"],sid)


@router.post("/newsroom/stories/{sid}/production-releases",status_code=201)
def release(sid: Id,body: C.Release,request: Request,user=User):
    return S.create_release(request.app.state.db,request.app.state.settings,user["id"],sid,body)


@router.get("/releases/{rid}")
def release_detail(rid: Id,request: Request,user=User):
    with request.app.state.db.connect() as c:
        c.execute("BEGIN")
        return S.release_detail(c,user["id"],rid)


@router.get("/releases/{rid}/download")
def release_download(rid: Id,request: Request,user=User):
    with request.app.state.db.connect() as c:
        row=S.owned_release(c,user["id"],rid)
        eid=row["export_id"]
    return S.download(request.app.state.db,user["id"],eid)
