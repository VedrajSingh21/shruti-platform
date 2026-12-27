"""Private project boundaries and explicit, non-destructive resource links."""
import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .auth import require_user
from .db import ident, now

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])
User = Depends(require_user)
TABLES = {"dataset": "datasets", "profile": "profiles", "experiment": "experiments", "audio": "audio"}


class ProjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=2000)


class LinkInput(BaseModel):
    kind: Literal["dataset", "profile", "experiment", "audio"]
    resource_id: str = Field(min_length=1, max_length=64)


class DeleteInput(BaseModel):
    confirm: Literal[True]


def owned(c, uid, pid):
    row = c.execute("SELECT * FROM projects WHERE id=? AND owner=?", (pid, uid)).fetchone()
    if not row:
        raise HTTPException(404, "Project not found.")
    return dict(row)


def response(c, uid, pid):
    project = owned(c, uid, pid)
    links = []
    for row in c.execute(
        "SELECT kind,resource,created FROM project_resources WHERE project=? AND owner=? ORDER BY created DESC,kind,resource",
        (pid, uid),
    ):
        table = TABLES[row["kind"]]
        cols = "name" if table == "datasets" else "report"
        resource = c.execute(f"SELECT {cols} FROM {table} WHERE owner=? AND id=?", (uid, row["resource"])).fetchone()
        if resource is None:
            continue
        title = resource["name"] if table == "datasets" else json.loads(resource["report"]).get("title") or json.loads(resource["report"]).get("name")
        links.append({"kind": row["kind"], "resource_id": row["resource"], "title": title, "created": row["created"]})
    project.pop("owner")
    return {**project, "resources": links}


@router.get("")
def list_projects(request: Request, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0, le=10000), user=User):
    with request.app.state.db.connect() as c:
        count = c.execute("SELECT count(*) FROM projects WHERE owner=?", (user["id"],)).fetchone()[0]
        rows = c.execute("""
            SELECT p.id,p.name,p.description,p.created,p.updated,
              (SELECT count(*) FROM project_resources r WHERE r.project=p.id AND r.owner=p.owner) AS resource_count
            FROM projects p WHERE p.owner=? ORDER BY p.updated DESC,p.id LIMIT ? OFFSET ?
        """, (user["id"], limit, offset)).fetchall()
    return {"items": [dict(r) for r in rows], "total": count, "limit": limit, "offset": offset}


@router.post("", status_code=201)
def create(body: ProjectInput, request: Request, user=User):
    uid, pid = user["id"], ident()
    if not body.name.strip():
        raise HTTPException(422, "Project name is required.")
    with request.app.state.db.connect(write=True) as c:
        if c.execute("SELECT count(*) FROM projects WHERE owner=?", (uid,)).fetchone()[0] >= 100:
            raise HTTPException(409, "Project limit reached.")
        try:
            c.execute("INSERT INTO projects VALUES(?,?,?,?,?,?)", (pid, uid, body.name.strip(), body.description.strip(), now(), now()))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "A project with this name already exists.") from None
        return response(c, uid, pid)


@router.get("/{pid}")
def detail(pid: str, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return response(c, user["id"], pid)


@router.patch("/{pid}")
def update(pid: str, body: ProjectInput, request: Request, user=User):
    uid = user["id"]
    if not body.name.strip():
        raise HTTPException(422, "Project name is required.")
    with request.app.state.db.connect(write=True) as c:
        owned(c, uid, pid)
        try:
            c.execute("UPDATE projects SET name=?,description=?,updated=? WHERE id=? AND owner=?", (body.name.strip(), body.description.strip(), now(), pid, uid))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "A project with this name already exists.") from None
        return response(c, uid, pid)


@router.post("/{pid}/resources")
def attach(pid: str, body: LinkInput, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        owned(c, uid, pid)
        table = TABLES[body.kind]
        if not c.execute(f"SELECT 1 FROM {table} WHERE id=? AND owner=?", (body.resource_id, uid)).fetchone():
            raise HTTPException(404, "Resource not found.")
        if c.execute("SELECT 1 FROM project_resources WHERE project=? AND kind=? AND resource=?", (pid, body.kind, body.resource_id)).fetchone():
            return response(c, uid, pid)
        if c.execute("SELECT count(*) FROM project_resources WHERE project=? AND owner=?", (pid, uid)).fetchone()[0] >= 500:
            raise HTTPException(409, "Project resource limit reached.")
        c.execute("INSERT INTO project_resources VALUES(?,?,?,?,?)", (pid, uid, body.kind, body.resource_id, now()))
        c.execute("UPDATE projects SET updated=? WHERE id=? AND owner=?", (now(), pid, uid))
        return response(c, uid, pid)


@router.post("/{pid}/resources/detach")
def detach(pid: str, body: LinkInput, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        owned(c, uid, pid)
        c.execute("DELETE FROM project_resources WHERE project=? AND owner=? AND kind=? AND resource=?", (pid, uid, body.kind, body.resource_id))
        c.execute("UPDATE projects SET updated=? WHERE id=? AND owner=?", (now(), pid, uid))
        return response(c, uid, pid)


@router.post("/{pid}/delete")
def delete(pid: str, body: DeleteInput, request: Request, user=User):
    with request.app.state.db.connect(write=True) as c:
        owned(c, user["id"], pid)
        # Detach current Atlas associations; immutable dataset snapshots retain their historical project evidence.
        c.execute("UPDATE atlas_datasets SET project_id=NULL,updated=? WHERE project_id=? AND owner=?", (now(), pid, user["id"]))
        c.execute("DELETE FROM projects WHERE id=? AND owner=?", (pid, user["id"]))
    return {"deleted": True, "resources_deleted": False}
