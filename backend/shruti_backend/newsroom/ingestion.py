"""Story import tools on the existing private newsroom boundary."""

import difflib
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path, PurePath
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import Response
from pydantic import Field

from ..audio_library import store as library
from ..audio_library.bridges import attach as link_audio
from ..auth import require_user
from ..db import digest, dumps, ident, now
from ..foundation import assets as shared_assets
from ..foundation import jobs as shared_jobs
from ..foundation.contracts import Document, Submit
from ..transcription import versions as transcript_versions
from . import production as prod
from . import service as svc
from .contracts import Id, Locale, RevisionInput, Segment, StoryInput, Strict
from .ingestion_parsers import (
    MAX_BYTES,
    MAX_TEXT,
    InvalidDocument,
    article_html,
    clean_text,
    extract,
    result,
)
from .ingestion_url import fetch

router = APIRouter(prefix="/api/v1/newsroom", tags=["newsroom"])
User = Depends(require_user)
EXTRACT_SLOTS = threading.BoundedSemaphore(2)
SOURCE_CHARS = 16000
MAX_DOCS = 100
MAX_OCR_PAGES = 20
DOC_METADATA = (
    "id,owner,kind,filename,mime,source_attribution,sha256,size,audio_asset,created"
)
MAX_OWNER_STORAGE = 128 * 1024 * 1024

MIMES = {
    "txt": "text/plain",
    "markdown": "text/markdown",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}
EXTENSIONS = {
    ".txt": "txt",
    ".md": "markdown",
    ".markdown": "markdown",
    ".docx": "docx",
    ".pdf": "pdf",
}


class URLImport(Strict):
    url: str = Field(min_length=8, max_length=2000)
    attribution: str = Field(min_length=1, max_length=300)
    rights_confirmed: Literal[True]


class AudioImport(Strict):
    asset_id: Id
    attribution: str = Field(min_length=1, max_length=300)
    rights_confirmed: Literal[True]
    confirms_recording_origin_disclosure: bool = False


class LinkImport(Strict):
    document_id: Id
    confirms_story_members_may_read: Literal[True]


class TranscriptImport(Strict):
    transcript_id: Id
    version: int = Field(ge=1)
    confirms_transcript_import: Literal[True]


class OCR(Strict):
    expected_page_count: int = Field(ge=1, le=MAX_OCR_PAGES)
    language: str = Field(min_length=2, max_length=20)
    content_type: Literal["printed", "handwritten", "mixed"] = "printed"
    permits_provider_processing: Literal[True]
    confirms_free_credits_and_no_billing: Literal[True]


class CreateImported(Strict):
    extraction_id: Id
    title: str = Field(min_length=1, max_length=200)
    source_language: Locale
    target_languages: list[Locale] = Field(min_length=1, max_length=4)
    reviewed_text: str = Field(min_length=1, max_length=SOURCE_CHARS)
    confirms_reviewed_extraction: Literal[True]
    rights_confirmed: Literal[True]


class ReviseImported(Strict):
    document_id: Id
    extraction_id: Id
    expected_version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=200)
    reviewed_text: str = Field(min_length=1, max_length=SOURCE_CHARS)
    reason: str = Field(min_length=1, max_length=500)
    confirms_reviewed_extraction: Literal[True]
    rights_confirmed: Literal[True]


class Restore(Strict):
    version: int = Field(ge=1)
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)
    confirm: Literal[True]


class ReviewRequest(Strict):
    version: int = Field(ge=1)
    confirm: Literal[True]


class Archive(Strict):
    archived: bool
    confirm: Literal[True]


class Note(Strict):
    version: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=2500)


def owner_doc(c, uid, did):
    row = c.execute(
        "SELECT * FROM news_ingestion_documents WHERE owner=? AND id=?", (uid, did)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Source import not found.")
    return dict(row)


def visible_doc(c, uid, sid, did):
    svc.access(c, uid, sid)
    row = c.execute(
        "SELECT d.* FROM news_ingestion_documents d JOIN news_ingestion_attachments a ON a.document=d.id AND a.story=? WHERE d.id=?",
        (sid, did),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Story attachment not found.")
    return dict(row)


def verified_original(c, row):
    if row["audio_asset"]:
        audio = library.owned(c, row["owner"], row["audio_asset"])
        library.verify_version(c, audio)
        if audio["checksum"] != row["sha256"] or audio["size"] != row["size"]:
            raise HTTPException(409, "Recording source integrity mismatch.")
        return None
    raw = bytes(row["original_bytes"])
    if len(raw) != row["size"] or digest(raw) != row["sha256"]:
        raise HTTPException(409, "Original source integrity mismatch.")
    return raw


def add_extraction(
    c, did, uid, extracted, method="local", job=None, transcript_version=None
):
    if (
        c.execute(
            "SELECT count(*) FROM news_ingestion_extractions WHERE document=?", (did,)
        ).fetchone()[0]
        >= 10
    ):
        raise HTTPException(409, "Source extraction revision limit reached.")
    if (
        len(extracted["text"]) > MAX_TEXT
        or len(dumps(extracted).encode()) > 4 * 1024 * 1024
    ):
        raise HTTPException(413, "Extraction exceeds local storage limit.")
    eid = ident()
    c.execute(
        "INSERT INTO news_ingestion_extractions(id,document,method,status,text,sections,warnings,sha256,job,transcript_version,actor,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            eid,
            did,
            method,
            extracted["status"],
            extracted["text"],
            dumps(extracted["sections"]),
            dumps(extracted["warnings"]),
            digest(dumps(extracted)),
            job,
            transcript_version,
            uid,
            now(),
        ),
    )
    return eid


def extraction_view(row):
    value = {
        "status": row["status"],
        "text": row["text"],
        "sections": json.loads(row["sections"]),
        "warnings": json.loads(row["warnings"]),
    }
    if digest(dumps(value)) != row["sha256"]:
        raise HTTPException(409, "Extraction checksum mismatch.")
    return {
        "id": row["id"],
        "document": row["document"],
        "method": row["method"],
        "sha256": row["sha256"],
        "created": row["created"],
        **value,
    }


def extraction(c, did, eid):
    row = c.execute(
        "SELECT * FROM news_ingestion_extractions WHERE document=? AND id=?", (did, eid)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Extraction not found.")
    return extraction_view(row)


def doc_view(c, row, uid, detail=True):
    if detail:
        verified_original(c, row)
    out = {
        k: row[k]
        for k in (
            "id",
            "kind",
            "filename",
            "mime",
            "source_attribution",
            "sha256",
            "size",
            "created",
        )
    }
    # A collaborator may read an explicitly shared document/transcript snapshot, but private library endpoints are owner-only.
    out["audio_asset"] = row["audio_asset"] if uid == row["owner"] else None
    out["recording_available"] = bool(row["audio_asset"])
    if row["audio_asset"]:
        audio = c.execute(
            "SELECT source_type,declared_source FROM library_audio WHERE id=? AND owner=?",
            (row["audio_asset"], row["owner"]),
        ).fetchone()
        if audio:
            out["recording_source_type"] = audio["source_type"]
            out["recording_declared_source"] = audio["declared_source"]
            if audio["source_type"] == "processed":
                out["recording_disclosure"] = (
                    "Processed derivative; not original interview evidence."
                )
            elif (
                audio["source_type"] == "provider_generated"
                or audio["declared_source"] == "ai_generated"
            ):
                out["recording_disclosure"] = (
                    "AI-generated or declared AI-generated recording; not original interview evidence."
                )

    extraction_columns = "*" if detail else "id,method,status,sha256,created"
    rows = c.execute(
        "SELECT "
        + extraction_columns
        + " FROM news_ingestion_extractions WHERE document=? ORDER BY created,id",
        (row["id"],),
    ).fetchall()
    out["extractions"] = [
        extraction_view(r)
        if detail
        else {k: r[k] for k in ("id", "method", "status", "sha256", "created")}
        for r in rows
    ]
    job = c.execute(
        "SELECT * FROM news_ingestion_ocr WHERE document=?", (row["id"],)
    ).fetchone()
    # Status is safe for explicit members; full underlying job remains submitter-owned.
    out["ocr_page_count"] = (
        ocr_page_count(c, row["id"]) if detail and row["kind"] == "pdf" else None
    )
    out["ocr_max_pages"] = MAX_OCR_PAGES
    out["ocr_job"] = (
        shared_jobs.view(shared_jobs.owned(c, row["owner"], job["job"]))
        if job and uid == row["owner"]
        else None
    )
    return out


def store_document(c, uid, kind, filename, mime, attribution, raw=None, audio=None):
    if (
        c.execute(
            "SELECT count(*) FROM news_ingestion_documents WHERE owner=?", (uid,)
        ).fetchone()[0]
        >= MAX_DOCS
    ):
        raise HTTPException(409, "Source import count limit reached.")
    size = len(raw) if raw is not None else audio["size"]
    if (
        raw is not None
        and c.execute(
            "SELECT coalesce(sum(size),0) FROM news_ingestion_documents WHERE owner=? AND original_bytes IS NOT NULL",
            (uid,),
        ).fetchone()[0]
        + size
        > MAX_OWNER_STORAGE
    ):
        raise HTTPException(409, "Source import storage limit reached.")
    did = ident()
    sha = digest(raw) if raw is not None else audio["checksum"]
    c.execute(
        "INSERT INTO news_ingestion_documents(id,owner,kind,filename,mime,source_attribution,sha256,size,original_bytes,audio_asset,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            did,
            uid,
            kind,
            filename,
            mime,
            attribution,
            sha,
            size,
            raw,
            audio["id"] if audio else None,
            now(),
        ),
    )
    return did


def safe_filename(name):
    name = PurePath((name or "source").replace("\\", "/")).name
    return re.sub(r"[\x00-\x1f\x7f]", "", name)[:180] or "source"


def validate_label(label):
    if not label.strip() or len(label) > 300 or any(ord(c) < 32 for c in label):
        raise HTTPException(422, "Source attribution must be supplied.")
    return label.strip()


def process(raw, kind):
    if not EXTRACT_SLOTS.acquire(blocking=False):
        raise HTTPException(503, "Document extraction capacity reached.")
    try:
        if kind == "pdf":
            # Parser gets only its bytes, never the server's API credentials or
            # workspace secrets. Timeout, page count, byte and filter caps apply.
            env = {
                k: v
                for k, v in os.environ.items()
                if k.upper()
                in {
                    "PATH",
                    "SYSTEMROOT",
                    "WINDIR",
                    "TMP",
                    "TEMP",
                    "LANG",
                    "LC_ALL",
                    "PYTHONUTF8",
                }
            }
            try:
                child = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "shruti_backend.newsroom.ingestion_pdf_worker",
                    ],
                    input=raw,
                    capture_output=True,
                    timeout=12,
                    env=env,
                    cwd=Path(__file__).resolve().parents[2],
                    check=True,
                )
                if len(child.stdout) > 4 * 1024 * 1024:
                    raise ValueError()
                return json.loads(child.stdout)
            except (subprocess.SubprocessError, OSError, ValueError):
                return result(
                    [],
                    ["PDF text parser failed or timed out within local limits."],
                    empty="unreadable",
                )
        return extract(raw, kind)
    except InvalidDocument as exc:
        # Preserve validly uploaded original and report explicit extraction failure; never create an empty or fake source.
        return result([], [str(exc)], empty="unreadable")
    finally:
        EXTRACT_SLOTS.release()


@router.post("/imports/documents", status_code=201)
def document_upload(
    request: Request,
    file: Annotated[UploadFile, File()],
    attribution: Annotated[str, Form()],
    rights_confirmed: Annotated[bool, Form()] = False,
    user=User,
):
    if not rights_confirmed:
        raise HTTPException(422, "Confirm authorization to use the source.")
    attribution = validate_label(attribution)
    filename = safe_filename(file.filename)
    kind = EXTENSIONS.get(PurePath(filename).suffix.lower())
    if not kind:
        raise HTTPException(415, "Choose TXT, Markdown, DOCX or PDF.")
    raw = file.file.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise HTTPException(413, "Document must be 1 byte–8 MiB.")
    extracted = process(raw, kind)
    with request.app.state.db.connect(write=True) as c:
        did = store_document(
            c, user["id"], kind, filename, MIMES[kind], attribution, raw
        )
        add_extraction(c, did, user["id"], extracted)
        return doc_view(c, owner_doc(c, user["id"], did), user["id"])


@router.post("/imports/url", status_code=201)
def url_upload(body: URLImport, request: Request, user=User):
    if request.app.state.settings.hosted:
        raise HTTPException(403, "URL imports are disabled in the hosted judging workspace. Upload an authorized document instead.")
    canonical, mime, encoding, raw = fetch(body.url)
    try:
        extracted = (
            article_html(raw, encoding)
            if mime != "text/plain"
            else result([{"section": "Text", "text": clean_text(raw.decode(encoding))}])
        )
    except (InvalidDocument, UnicodeError):
        extracted = result(
            [], ["Public response could not be decoded safely."], empty="unreadable"
        )
    if extracted["status"] == "unreadable" or not extracted["text"].strip():
        raise HTTPException(
            422,
            "No accessible public article text; no restricted/raw article has been saved.",
        )
    with request.app.state.db.connect(write=True) as c:
        did = store_document(
            c,
            user["id"],
            "url",
            "article.html" if mime != "text/plain" else "article.txt",
            mime,
            validate_label(body.attribution) + " · " + canonical,
            raw,
        )
        add_extraction(c, did, user["id"], extracted)
        return doc_view(c, owner_doc(c, user["id"], did), user["id"])


@router.post("/imports/recordings", status_code=201)
def recording_upload(body: AudioImport, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        asset = library.owned(c, uid, body.asset_id)
        library.verify_version(c, asset)
        if (
            asset["source_type"] in {"processed", "provider_generated"}
            or asset["declared_source"] == "ai_generated"
        ) and not body.confirms_recording_origin_disclosure:
            raise HTTPException(
                422,
                "Confirm the recording is processed or AI-generated, not an original interview.",
            )
        existing = c.execute(
            "SELECT id FROM news_ingestion_documents WHERE owner=? AND audio_asset=?",
            (uid, asset["id"]),
        ).fetchone()
        if existing:
            return doc_view(c, owner_doc(c, uid, existing[0]), uid)
        kind = "video" if asset["mime"].startswith("video/") else "audio"
        did = store_document(
            c,
            uid,
            kind,
            asset["filename"],
            asset["mime"],
            validate_label(body.attribution),
            audio=asset,
        )
        return doc_view(c, owner_doc(c, uid, did), uid)


@router.get("/imports")
def imports(
    request: Request,
    user=User,
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
):
    with request.app.state.db.connect() as c:
        rows = c.execute(
            "SELECT "
            + DOC_METADATA
            + " FROM news_ingestion_documents WHERE owner=? ORDER BY created DESC,id DESC LIMIT ? OFFSET ?",
            (user["id"], limit, offset),
        ).fetchall()
        return {"items": [doc_view(c, dict(row), user["id"], False) for row in rows]}


@router.get("/imports/{did}")
def import_detail(did: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return doc_view(c, owner_doc(c, user["id"], did), user["id"])


def download(c, row, uid):
    raw = verified_original(c, row)
    if raw is None:
        if uid != row["owner"]:
            raise HTTPException(
                403, "Recording bytes remain private to the original uploader."
            )
        # Audio playback/download uses the existing range-aware library authorization.
        raise HTTPException(409, "Download this recording from Audio Library.")
    # Never inline HTML/PDF/office files in a browser.
    suffix = {
        "txt": ".txt",
        "markdown": ".md",
        "docx": ".docx",
        "pdf": ".pdf",
        "url": ".txt",
    }.get(row["kind"], ".bin")
    return Response(
        raw,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="source-{row["id"]}{suffix}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "X-Shruti-Source-Sha256": row["sha256"],
        },
    )


@router.get("/imports/{did}/download")
def original(did: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        return download(c, owner_doc(c, user["id"], did), user["id"])


def ocr_page_count(c, did):
    row = c.execute(
        "SELECT * FROM news_ingestion_extractions WHERE document=? AND method='local' ORDER BY created DESC LIMIT 1",
        (did,),
    ).fetchone()
    if not row:
        return None
    local = extraction_view(row)
    pages = [s.get("page") for s in local["sections"]]
    return len(pages) if pages and pages == list(range(1, len(pages) + 1)) else None


@router.post("/imports/{did}/ocr", status_code=202)
def queue_ocr(did: Id, body: OCR, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        doc = owner_doc(c, uid, did)
        raw = verified_original(c, doc)
        if doc["kind"] != "pdf":
            raise HTTPException(422, "Only supported scanned PDFs may use Document AI.")
        existing = c.execute(
            "SELECT job FROM news_ingestion_ocr WHERE document=?", (did,)
        ).fetchone()
        if existing:
            return shared_jobs.view(shared_jobs.owned(c, uid, existing["job"]))
        if ocr_page_count(c, did) != body.expected_page_count:
            raise HTTPException(
                409,
                "OCR page count changed, unavailable or does not match your reviewed plan.",
            )
        if not c.execute(
            "SELECT 1 FROM news_ingestion_extractions WHERE document=? AND status IN ('needs_ocr','partial')",
            (did,),
        ).fetchone():
            raise HTTPException(
                409,
                "Use local extraction; OCR is only offered for incomplete/scanned PDFs.",
            )
        ws = c.execute(
            "SELECT id FROM shared_workspaces WHERE owner=? AND name=?",
            (uid, "Newsroom source imports"),
        ).fetchone()
        if not ws:
            wid = ident()
            c.execute(
                "INSERT INTO shared_workspaces VALUES(?,?,?,?)",
                (wid, uid, "Newsroom source imports", now()),
            )
        else:
            wid = ws["id"]
        asset = shared_assets.put(
            c, uid, wid, "uploaded_document", "application/pdf", raw, source_ref=did
        )
        sub = Submit(
            workspace_id=wid,
            idempotency_key="ocr-" + did,
            input=Document(
                operation="document_processing",
                asset_id=asset["id"],
                language=body.language,
                content_type=body.content_type,
            ),
            permits_provider_processing=True,
            confirms_free_credits_and_no_billing=True,
        )
        job = shared_jobs.enqueue(c, request.app.state.settings, user, sub)
        c.execute(
            "INSERT INTO news_ingestion_ocr VALUES(?,?,?,?,?)",
            (did, job["id"], asset["id"], uid, now()),
        )
        return job


@router.post("/imports/{did}/ocr/materialize")
def materialize_ocr(did: Id, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        doc = owner_doc(c, uid, did)
        verified_original(c, doc)
        record = c.execute(
            "SELECT * FROM news_ingestion_ocr WHERE document=? AND actor=?", (did, uid)
        ).fetchone()
        if not record:
            raise HTTPException(404, "No OCR job found.")
        job = shared_jobs.owned(c, uid, record["job"])
        if job["status"] != "completed":
            return {"status": job["status"], "job": shared_jobs.view(job)}
        existing = c.execute(
            "SELECT * FROM news_ingestion_extractions WHERE document=? AND job=?",
            (did, job["id"]),
        ).fetchone()
        if existing:
            return extraction_view(existing)
        input_asset, _ = shared_assets.read(c, uid, record["asset"], job["workspace"])
        _, input_blob = shared_assets.read(c, uid, job["input_ref"], job["workspace"])
        input_spec = json.loads(input_blob)
        if (
            input_asset["checksum"] != doc["sha256"]
            or job["operation"] != "document_processing"
            or input_spec.get("asset_id") != record["asset"]
            or input_spec.get("input_asset_sha256") != doc["sha256"]
        ):
            raise HTTPException(409, "OCR input provenance mismatch.")
        _, blob = shared_assets.read(c, uid, job["output_ref"], job["workspace"])
        pages = json.loads(blob)["pages"]
        if len(pages) != ocr_page_count(c, did):
            raise HTTPException(409, "Provider OCR did not return every planned page.")
        sections = [
            {"page": p["page_num"], "text": "\n".join(b["text"] for b in p["blocks"])}
            for p in pages
        ]
        extracted = result(
            sections, ["Provider OCR draft; review each page against the original."]
        )
        if not extracted["text"].strip():
            raise HTTPException(409, "OCR returned no readable text.")
        return extraction(
            c,
            did,
            add_extraction(c, did, uid, extracted, "sarvam_document", job=job["id"]),
        )


@router.post("/imports/{did}/transcript")
def attach_transcript(did: Id, body: TranscriptImport, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        doc = owner_doc(c, uid, did)
        verified_original(c, doc)
        row, req = transcript_versions.verified_source(c, uid, body.transcript_id)
        if (
            not doc["audio_asset"]
            or req["source_asset"] != doc["audio_asset"]
            or req["source_sha"] != doc["sha256"]
        ):
            raise HTTPException(
                409, "Transcript belongs to another original recording."
            )
        rev = transcript_versions.revision(c, row, body.version)
        if rev["kind"] not in ("provider_original", "human_corrected"):
            raise HTTPException(
                422,
                "Use an original or corrected transcript, not a translation or subtitle rendition.",
            )
        existing = c.execute(
            "SELECT * FROM news_ingestion_extractions WHERE document=? AND transcript_version=?",
            (did, rev["id"]),
        ).fetchone()
        if existing:
            return extraction_view(existing)
        # Keep actual cue timestamps where available without claiming complete timings.
        sections = [
            {
                "start_ms": x["start_ms"],
                "end_ms": x["end_ms"],
                "speaker": x["speaker"],
                "text": x["text"],
            }
            for x in rev["cues"]
        ]
        if len(sections) > 500:
            sections = []
        extracted = {
            "status": "partial",
            "text": rev["text"],
            "sections": sections,
            "warnings": [
                "Imported transcript draft; compare it against the original recording."
            ],
        }
        return extraction(
            c,
            did,
            add_extraction(
                c, did, uid, extracted, "transcript", transcript_version=rev["id"]
            ),
        )


def make_segments(text):
    text = text.strip()
    if not text:
        raise HTTPException(422, "A reviewed narrative source is required.")
    if len(text) > SOURCE_CHARS:
        raise HTTPException(
            413,
            "Story source exceeds 16,000 characters; choose a shorter reviewed excerpt. Original remains preserved.",
        )
    # Exact paragraph contents; long paragraphs split on whitespace, never silently truncated.
    pieces = []
    for paragraph in re.split(r"\n\s*\n", text):
        p = paragraph.strip()
        while p:
            if len(p) <= 2500:
                pieces.append(p)
                break
            split = p.rfind(" ", 0, 2501)
            if split <= 0:
                split = 2500
            pieces.append(p[:split].strip())
            p = p[split:].strip()
    if len(pieces) > 20:
        raise HTTPException(
            413,
            "Story exceeds 20 source segments. Combine short paragraphs or select a reviewed excerpt.",
        )
    return [Segment(key=f"segment-{i}", text=t) for i, t in enumerate(pieces, 1)]


def link_document(c, uid, sid, doc):
    svc.access(c, uid, sid, {"owner", "editor"})
    verified_original(c, doc)
    if not c.execute(
        "SELECT 1 FROM news_ingestion_attachments WHERE story=? AND document=?",
        (sid, doc["id"]),
    ).fetchone():
        if doc["audio_asset"]:
            link_audio(c, uid, doc["audio_asset"], "story", sid, True)
        c.execute(
            "INSERT INTO news_ingestion_attachments VALUES(?,?,?,?)",
            (sid, doc["id"], uid, now()),
        )
        svc.event(
            c, sid, uid, "source_attachment_added", doc["id"], {"sha256": doc["sha256"]}
        )


def require_extracted(c, doc, eid):
    verified_original(c, doc)
    extracted = extraction(c, doc["id"], eid)
    if (
        extracted["status"] not in ("extracted", "partial")
        or not extracted["text"].strip()
    ):
        raise HTTPException(
            409,
            "A readable extraction or imported transcript is required; the original was preserved.",
        )
    return extracted


def bind_source(c, uid, sid, version, doc, eid):
    link_document(c, uid, sid, doc)
    c.execute(
        "INSERT INTO news_ingestion_source_links VALUES(?,?,?,?,?,?)",
        (sid, version, doc["id"], eid, uid, now()),
    )
    svc.event(
        c,
        sid,
        uid,
        "source_imported",
        doc["id"],
        {"source_version": version, "extraction_id": eid},
    )


@router.post("/imports/{did}/story", status_code=201)
def create_imported(did: Id, body: CreateImported, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        doc = owner_doc(c, uid, did)
        require_extracted(c, doc, body.extraction_id)
        story = svc.create_story(
            c,
            uid,
            StoryInput(
                title=body.title,
                segments=make_segments(body.reviewed_text),
                rights_confirmed=True,
                source_language=body.source_language,
                target_languages=body.target_languages,
            ),
        )
        bind_source(c, uid, story["id"], 1, doc, body.extraction_id)
        return story


@router.post("/stories/{sid}/sources/import", status_code=201)
def revise_imported(sid: Id, body: ReviseImported, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        svc.access(c, uid, sid, {"owner", "editor"})
        doc = owner_doc(c, uid, body.document_id)
        require_extracted(c, doc, body.extraction_id)
        revised = svc.change_source(
            c,
            uid,
            sid,
            RevisionInput(
                title=body.title,
                segments=make_segments(body.reviewed_text),
                rights_confirmed=True,
                expected_version=body.expected_version,
                reason=body.reason,
                invalidate_all=True,
            ),
        )
        bind_source(c, uid, sid, revised["source"]["version"], doc, body.extraction_id)
        return revised


@router.post("/stories/{sid}/attachments")
def attach_document(sid: Id, body: LinkImport, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        doc = owner_doc(c, uid, body.document_id)
        link_document(c, uid, sid, doc)
        return doc_view(c, doc, uid)


@router.get("/stories/{sid}/attachments")
def attachments(sid: Id, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect() as c:
        svc.access(c, uid, sid)
        columns = ",".join("d." + k for k in DOC_METADATA.split(","))
        rows = c.execute(
            "SELECT "
            + columns
            + " FROM news_ingestion_documents d JOIN news_ingestion_attachments a ON a.document=d.id AND a.story=? ORDER BY d.created,d.id",
            (sid,),
        ).fetchall()
        links = [
            dict(x)
            for x in c.execute(
                "SELECT source_version,document,extraction,created FROM news_ingestion_source_links WHERE story=? ORDER BY source_version",
                (sid,),
            )
        ]
        return {
            "items": [doc_view(c, dict(x), uid, False) for x in rows],
            "source_links": links,
        }


@router.get("/stories/{sid}/attachments/{did}")
def attachment(sid: Id, did: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        row = visible_doc(c, user["id"], sid, did)
        out = doc_view(c, row, user["id"])
        if row["audio_asset"]:
            out["story_recording_stream"] = (
                "/api/v1/newsroom/stories/" + sid + "/attachments/" + did + "/stream"
            )
        return out


@router.head("/stories/{sid}/attachments/{did}/stream", include_in_schema=False)
@router.get("/stories/{sid}/attachments/{did}/stream")
def attachment_recording(sid: Id, did: Id, request: Request, user=User):
    db = request.app.state.db
    with db.connect() as c:
        row = visible_doc(c, user["id"], sid, did)
        if not row["audio_asset"]:
            raise HTTPException(404, "Story recording not found.")
        verified_original(c, row)
    # Authorization is tied to this exact explicitly attached recording and story.
    response = library.streaming(
        db,
        row["owner"],
        row["audio_asset"],
        request.headers.get("range"),
        head=request.method == "HEAD",
        if_range=request.headers.get("if-range"),
    )
    response.headers["Content-Disposition"] = response.headers[
        "Content-Disposition"
    ].replace(row["audio_asset"], did)
    return response


@router.head("/stories/{sid}/attachments/{did}/download", include_in_schema=False)
@router.get("/stories/{sid}/attachments/{did}/download")
def download_attachment(sid: Id, did: Id, request: Request, user=User):
    db = request.app.state.db
    with db.connect() as c:
        row = visible_doc(c, user["id"], sid, did)
        if not row["audio_asset"]:
            return download(c, row, user["id"])
        verified_original(c, row)
    response = library.streaming(
        db,
        row["owner"],
        row["audio_asset"],
        request.headers.get("range"),
        original=True,
        attachment=True,
        head=request.method == "HEAD",
        if_range=request.headers.get("if-range"),
    )
    response.headers["Content-Disposition"] = response.headers[
        "Content-Disposition"
    ].replace(row["audio_asset"], did)
    return response


@router.get("/stories/{sid}/source-diff")
def source_diff(
    sid: Id,
    request: Request,
    base: int = Query(..., ge=1),
    head: int = Query(..., ge=1),
    user=User,
):
    with request.app.state.db.connect() as c:
        svc.access(c, user["id"], sid)
        a, b = svc.get_source(c, sid, base), svc.get_source(c, sid, head)

        def lines(v):
            output = [v["payload"]["title"]]
            for segment in v["payload"]["segments"]:
                output.append(f"{segment['key']}: {segment['text']}")
                output.extend(
                    f"  claim {claim['key']}: {dumps(claim)}"
                    for claim in segment["claims"]
                )
            return output

        return {
            "base": a["version"],
            "head": b["version"],
            "diff": "\n".join(
                difflib.unified_diff(
                    lines(a),
                    lines(b),
                    fromfile=str(base),
                    tofile=str(head),
                    lineterm="",
                )
            ),
        }


@router.post("/stories/{sid}/sources/restore", status_code=201)
def restore_source(sid: Id, body: Restore, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        story, _ = svc.access(c, uid, sid, {"owner", "editor"})
        if body.version >= story["current_version"]:
            raise HTTPException(422, "Choose an earlier source version.")
        old = svc.get_source(c, sid, body.version)
        segments = [
            Segment(
                key=x["key"],
                text=x["text"],
                claims=[
                    {k: v for k, v in claim.items() if k != "source_span"}
                    for claim in x["claims"]
                ],
            )
            for x in old["payload"]["segments"]
        ]
        new = svc.change_source(
            c,
            uid,
            sid,
            RevisionInput(
                title=old["payload"]["title"],
                segments=segments,
                rights_confirmed=True,
                expected_version=body.expected_version,
                reason=body.reason,
                invalidate_all=True,
            ),
        )
        for x in c.execute(
            "SELECT document,extraction FROM news_ingestion_source_links WHERE story=? AND source_version=?",
            (sid, body.version),
        ).fetchall():
            c.execute(
                "INSERT INTO news_ingestion_source_links VALUES(?,?,?,?,?,?)",
                (
                    sid,
                    new["source"]["version"],
                    x["document"],
                    x["extraction"],
                    uid,
                    now(),
                ),
            )
        svc.event(
            c,
            sid,
            uid,
            "source_restored_as_draft",
            new["source"]["version"],
            {"restored_revision": body.version},
        )
        return new


def lifecycle(c, story):
    sid = story["id"]
    source, states = prod.current_status(c, story)
    version = source["version"]
    state_names = {x["state"] for x in states}
    approved = c.execute(
        "SELECT max(version) FROM news_source_reviews WHERE story=?", (sid,)
    ).fetchone()[0]
    if c.execute(
        "SELECT 1 FROM news_ingestion_archive WHERE story=?", (sid,)
    ).fetchone():
        state = "archived"
    elif "stale_source" in state_names or (
        approved and approved < version and not source["approved"]
    ):
        state = "stale_following_revision"
    elif source["approved"]:
        if state_names == {"approved"}:
            plan = prod.prepare_release(c, story)
            if (
                plan["ready"]
                and c.execute(
                    "SELECT 1 FROM news_releases WHERE story=? AND checksum=?",
                    (sid, plan["approval_checksum"]),
                ).fetchone()
            ):
                state = "released"
            elif plan["ready"]:
                state = "ready_for_approval"
            else:
                state = "verification_pending"
        elif any(x["asset_id"] for x in states):
            state = "verification_pending"
        elif any(x["variant_id"] for x in states):
            state = "in_production"
        else:
            state = "source_approved"
    elif c.execute(
        "SELECT 1 FROM news_ingestion_review_requests WHERE story=? AND source_version=?",
        (sid, version),
    ).fetchone():
        state = "editorial_review"
    elif c.execute(
        "SELECT 1 FROM news_ingestion_source_links WHERE story=? AND source_version=?",
        (sid, version),
    ).fetchone():
        state = "source_imported"
    else:
        state = "draft"
    return {
        "state": state,
        "version": version,
        "approved_version": approved,
        "source_approved": source["approved"],
        "scope": "Private editorial workflow; released means exact private release package.",
    }


@router.get("/stories/{sid}/lifecycle")
def status(sid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        story, _ = svc.access(c, user["id"], sid)
        return lifecycle(c, story)


@router.post("/stories/{sid}/review-request")
def request_review(sid: Id, body: ReviewRequest, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        story, _ = svc.access(c, uid, sid, {"owner", "editor"})
        if (
            story["current_version"] != body.version
            or svc.get_source(c, sid, body.version)["approved"]
        ):
            raise HTTPException(
                409, "Only the current unapproved source can enter editorial review."
            )
        c.execute(
            "INSERT OR IGNORE INTO news_ingestion_review_requests VALUES(?,?,?,?)",
            (sid, body.version, uid, now()),
        )
        svc.event(c, sid, uid, "source_review_requested", body.version)
        return lifecycle(c, story)


@router.post("/stories/{sid}/archive")
def archive(sid: Id, body: Archive, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        story, role = svc.access(c, uid, sid)
        if role != "owner":
            raise HTTPException(403, "Only the story owner can archive or restore it.")
        if body.archived:
            c.execute(
                "INSERT OR IGNORE INTO news_ingestion_archive VALUES(?,?,?)",
                (sid, uid, now()),
            )
        else:
            c.execute("DELETE FROM news_ingestion_archive WHERE story=?", (sid,))
        svc.event(
            c, sid, uid, "story_archived" if body.archived else "story_unarchived", sid
        )
        return lifecycle(c, story)


@router.get("/stories/{sid}/notes")
def notes(sid: Id, request: Request, user=User):
    with request.app.state.db.connect() as c:
        svc.access(c, user["id"], sid)
        return {
            "items": [
                dict(x)
                for x in c.execute(
                    "SELECT * FROM news_ingestion_notes WHERE story=? ORDER BY created DESC,id",
                    (sid,),
                )
            ]
        }


@router.post("/stories/{sid}/notes", status_code=201)
def add_note(sid: Id, body: Note, request: Request, user=User):
    uid = user["id"]
    with request.app.state.db.connect(write=True) as c:
        svc.access(c, uid, sid, {"owner", "editor", "reviewer"})
        svc.get_source(c, sid, body.version)
        if (
            c.execute(
                "SELECT count(*) FROM news_ingestion_notes WHERE story=?", (sid,)
            ).fetchone()[0]
            >= 300
        ):
            raise HTTPException(409, "Editorial note limit reached.")
        nid = ident()
        c.execute(
            "INSERT INTO news_ingestion_notes VALUES(?,?,?,?,?,?)",
            (nid, sid, body.version, uid, body.text, now()),
        )
        svc.event(
            c, sid, uid, "editorial_note_added", nid, {"source_version": body.version}
        )
        return {"id": nid}
