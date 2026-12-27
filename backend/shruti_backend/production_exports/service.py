"""Private immutable byte artifacts from existing editorial and production services."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import tempfile
import threading
import zipfile
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from ..audio_library import store as audio
from ..audio_library.media import CHUNK, file_hash
from ..comparison_lab import service as comparison
from ..db import digest, dumps, ident, now
from ..newsroom import editions, production, service as news
from ..speech_verification import service as verification
from ..studio import service as studio
from ..transcription import versions as tx
from . import media, pdf_report
from .contracts import Export, Release

SLOT = threading.BoundedSemaphore(1)
DOWNLOAD_SLOTS = threading.BoundedSemaphore(4)
MAX_STORED_BYTES = 256 * 1024 * 1024
MAX_COUNT = 200
MAX_DOC = 12 * 1024 * 1024


def fail(code, detail):
    raise HTTPException(code, detail)


def checked(payload, checksum):
    result = json.loads(payload)
    if digest(dumps(result)) != checksum:
        fail(409, "Stored production evidence checksum mismatch.")
    return result


def private_scope():
    return "Private editorial artifact, not external publication, independent fact-check or population-level performance evidence."


def txt(value):
    return (value.rstrip() + "\n").encode("utf-8") if value.strip() else fail(409, "No nonempty text evidence.")


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def flatten(value, prefix=""):
    if isinstance(value, dict):
        for key, v in value.items():
            yield from flatten(v, f"{prefix}.{key}" if prefix else str(key))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from flatten(v, f"{prefix}[{i}]")
    else:
        yield prefix, "" if value is None else str(value)


def csv_cell(s):
    # Prevent spreadsheet formula execution in user-controlled values.
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) or s.startswith(("\t","\r","\n")) else s


def document(value, fmt, text=None):
    if fmt == "txt":
        raw, mime = txt(text or ""), "text/plain"
    elif fmt == "json":
        raw, mime = json_bytes(value), "application/json"
    elif fmt == "md":
        # JSON fenced evidence; escape raw backticks and markdown/HTML markup.
        safe = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).replace("`","\\u0060").replace("<","\\u003c").replace(">","\\u003e")
        raw, mime = txt("# Shruti private evidence\n\n" + private_scope() + "\n\n```json\n" + safe + "\n```"), "text/markdown"
    elif fmt == "pdf":
        raw, mime = pdf_report.render(value, private_scope()), "application/pdf"
    elif fmt == "csv":
        buffer = io.StringIO(newline="")
        w = csv.writer(buffer)
        w.writerow(["field", "value"])
        for key, val in flatten(value):
            w.writerow([csv_cell(key), csv_cell(val)])
        raw, mime = buffer.getvalue().encode("utf-8"), "text/csv"
    else:
        fail(422, "Unknown document format.")
    if not raw or len(raw) > MAX_DOC:
        fail(413, "Document exceeds the 12 MiB export limit.")
    return raw, mime


def owned_release(c, uid, rid):
    row = c.execute("SELECT * FROM production_releases WHERE id=? AND owner=?", (rid,uid)).fetchone()
    if not row:
        fail(404, "Production release not found.")
    news.access(c,uid,row["story"],{"owner"},mutable=False)
    return row


def generated_edition(c, uid, story, source, lang):
    # Choose the most recent full-source edition for this language. Never fall
    # back to a superseded reviewed recording after a newer one was produced.
    full = [s["key"] for s in source["payload"]["segments"]]
    rows = c.execute(
        "SELECT id,manifest FROM news_editions WHERE story=? AND owner=? AND language=? AND source_version=? ORDER BY rowid DESC",
        (story["id"],uid,lang,source["version"]),
    ).fetchall()
    chosen = next((r for r in rows if json.loads(r["manifest"])["segment_keys"] == full), None)
    if not chosen:
        return None
    try:
        row, _, _, _ = editions.edition(c, uid, chosen["id"], write=True)
        rev = editions.revision(c,row)
        if not rev:
            return None
        approval = editions.valid_approval(c,row,story,source,rev)
        if [x["segment_key"] for x in rev["payload"]["segments"]] != full:
            fail(409,"Edition does not cover all current source segments in order.")
        last = c.execute(
            "SELECT generation FROM news_edition_generations WHERE edition=? AND version=? ORDER BY rowid DESC LIMIT 1",
            (row["id"],rev["version"]),
        ).fetchone()
        if not last:
            return None
        link,g = editions.generation(c,row,last["generation"])
        if g["status"] != "completed" or not g["assembled_asset"]:
            fail(409,"Latest edition audio is not complete.")
        ar = audio.owned(c,uid,g["assembled_asset"],row["workspace"])
        audio.verify_version(c,ar)
        if ar["source_type"]!="provider_generated" or (len(g["parts"])>1 and ar["source_ref"] != g["id"]) or (len(g["parts"])==1 and (g["parts"][0]["audio_asset"]!=ar["id"] or ar["source_ref"]!=g["parts"][0]["job"]["output_ref"])):
            fail(409,"Edition audio provenance changed.")
        latest = c.execute(
            "SELECT request FROM news_edition_verifications WHERE generation=? ORDER BY rowid DESC LIMIT 1",(g["id"],),
        ).fetchone()
        if not latest:
            fail(409,"Edition needs actual transcription and listening review.")
        v = editions.verification_view(c,row,g["id"],latest["request"])
        if v["status"]!="completed" or not v.get("transcript_id") or not v.get("transcript_checksum"):
            fail(409,"Latest edition speech verification is incomplete.")
        review = c.execute(
            "SELECT * FROM news_edition_listen_reviews WHERE generation=? ORDER BY rowid DESC LIMIT 1",(g["id"],)
        ).fetchone()
        if not review or review["request"]!=latest["request"] or review["decision"]!="approved" or review["audio_checksum"]!=ar["checksum"] or review["transcript_checksum"]!=v["transcript_checksum"]:
            fail(409,"Latest exact audio and actual transcription require approved listening review.")
        if review["reviewer"] == uid or not c.execute(
            "SELECT 1 FROM news_members WHERE story=? AND user_id=? AND role='reviewer'",
            (story["id"], review["reviewer"]),
        ).fetchone():
            fail(409, "Current release requires an invited independent reviewer, not an owner or editor self-approval.")
        served = c.execute(
            "SELECT audio_checksum FROM news_edition_served WHERE generation=? AND listener=?",
            (g["id"], review["reviewer"]),
        ).fetchone()
        if not served or served[0] != ar["checksum"]:
            fail(409, "Independent reviewer must open the exact retained recording.")
        transcript_row, request = tx.verified_source(c,uid,v["transcript_id"])
        transcript = tx.revision(c,transcript_row,1)
        if request["source_asset"]!=ar["id"] or transcript["checksum"]!=v["transcript_checksum"] or not transcript["text"].strip():
            fail(409,"Transcript provenance differs from approved edition.")
        scripts = []
        for vid, part in zip(approval["variants"],rev["payload"]["segments"],strict=True):
            variant = news.get_variant(c,story["id"],vid)
            # valid_approval verifies current-source segment hashes; check head
            # again so a newer script revision cannot become silently superseded.
            head = news.active_variant(c,story["id"],part["segment_key"],lang)
            if not head or head["id"] != vid:
                fail(409,"A newer script revision supersedes the approved edition.")
            scripts.append({"id":vid,"version":variant["version"],"checksum":variant["checksum"],"script":part["text"],"bindings":part["bindings"],"approval":news.script_approval(c,variant)})
        if len(scripts)!=len(full):
            fail(409,"Approved script coverage changed.")
        related=[]
        for run in c.execute("SELECT id FROM speech_verification_runs WHERE owner=? AND asset=? AND generation=? ORDER BY created,id",(uid,ar["id"],g["id"])).fetchall():
            r=verification.load(c,{"id":uid},run["id"])
            evidence=verification.view(c,{"id":uid},r)
            related.append(evidence)
        # A newer unresolved finding cannot be silently discarded. Require
        # the actual workflow to resolve it; ASR mismatch alone is not proof.
        if related and (related[-1]["stale"] or related[-1]["status"] not in ("screening_passed","correction_verified","approved_for_release")):
            fail(409,"Latest linked speech-verification evidence is stale or unresolved.")
        return {
            "language":lang,"kind":"generated_edition","edition_id":row["id"],"edition_version":rev["version"],
            "edition_checksum":rev["checksum"],"edition_approval":approval,"scripts":scripts,
            "generation":g,"audio":{"asset_id":ar["id"],"sha256":ar["checksum"],"size":ar["size"],"mime":ar["mime"],"duration_ms":ar["duration_ms"]},
            "transcript":{"id":transcript_row["id"],"source_checksum":request["source_sha"],"configuration":json.loads(request["configuration"]),"duration_ms":request["duration_ms"],"revision":transcript},
            "verification":v,"speech_verification_reports":related,"review":dict(review),"synthetic_audio":True,
            "disclosure":"AI-generated narration; provider transcription and editor attestation are not independent proof of external factual correctness.",
        }
    except HTTPException as e:
        if e.status_code in (404,409,422):
            return {"language":lang,"blocker":str(e.detail)}
        raise


def release_plan(c, uid, sid, languages=None):
    story,_ = news.access(c,uid,sid,{"owner"},mutable=False)
    source = news.get_source(c,sid,story["current_version"])
    available=json.loads(story["target_languages"])
    requested=available if languages is None else languages
    if not requested or len(set(requested))!=len(requested) or not set(requested)<=set(available):
        fail(422,"Choose distinct target languages configured on this story.")
    selected=[lang for lang in available if lang in requested]
    blockers=[]
    if news.is_archived(c,sid):
        blockers.append({"state":"archived"})
    if not source["approved"]:
        blockers.append({"state":"needs_source_approval"})
    results=[]
    if not blockers:
        for lang in selected:
            alternate=generated_edition(c,uid,story,source,lang)
            # When actual edition audio exists but its evidence remains unresolved,
            # report it rather than hiding the latest result by choosing old tracks.
            if alternate and "blocker" in alternate:
                blockers.append({"language":lang,"state":alternate["blocker"]})
                continue
            if alternate:
                results.append(alternate);continue
            tracks=[production.editorial_status(c,story,source,s,lang,verify_bytes=True) for s in source["payload"]["segments"]]
            rejected=[{"language":lang,"segment_key":s["segment_key"],"state":s["state"] if s["state"]!="approved" else "needs_independent_review"} for s in tracks if s["state"]!="approved" or not production.independent_segment_review(c,story,s)]
            if rejected:
                blockers.extend(rejected);continue
            # Existing newsroom per-script pipeline also carries exact script,
            # checksum, transcript, listening review and modification evidence.
            results.append({"language":lang,"kind":"approved_segments","segments":tracks,"synthetic_audio":any(t["source_kind"]=="synthetic_narration" for t in tracks),"disclosure":"Approved manually attached narration. Synthetic and processed recordings are disclosed per track."})
    manifest=None
    if not blockers:
        manifest={"format":"shruti-production-manifest-v1","story_id":sid,"source_version":source["version"],"source_sha256":source["checksum"],"source":source["payload"],"source_approval":source["approval"],"languages":selected,"editions":results,"synthetic_audio_present":any(x["synthetic_audio"] for x in results),"corrections":production.corrections(c,story),"scope":private_scope(),"limitations":["Export does not establish real-world factual truth or external publication.","Historical downloads cannot be recalled automatically.","Subtitles included only when exact timed cues exist; manually attached transcript screens are untimed."]}
    return {"ready":not blockers,"blockers":blockers,"languages":selected,"manifest":manifest,"approval_checksum":digest(dumps(manifest)) if manifest else None}


def prepare_document(db,uid,b):
    with db.connect() as c:
        if b.kind=="transcript":
            r,req=tx.verified_source(c,uid,b.resource_id)
            v=tx.revision(c,r,b.version)
            value={"transcript_id":r["id"],"source_asset":req["source_asset"],"source_checksum":req["source_sha"],"configuration":json.loads(req["configuration"]),"revision":v}
            if b.format in ("srt","vtt"):
                raw,mime=tx.export(v,req["duration_ms"],b.format)
                return txt(raw),mime,value
            return (*document(value,b.format,v["text"]),value)
        if b.kind=="studio_script":
            r=studio.owned_script(c,uid,b.resource_id)
            v=studio.version(c,r,b.version)
            value={"script_id":r["id"],"workspace_id":r["workspace"],"revision":v,"scope":"Studio working script; not approved editorial source unless separately reviewed."}
            return (*document(value,b.format,"\n\n".join(s["text"] for s in v["segments"])),value)
        if b.kind=="story":
            row,_=news.access(c,uid,b.resource_id,{"owner"},mutable=False)
            source=news.get_source(c,row["id"],b.version if b.version is not None else row["current_version"])
            if not source["approved"]:
                fail(409,"Approve exact source before exporting an approved script.")
            value={"source":source,"scope":private_scope(),"historical":row["current_version"]!=source["version"]}
            return (*document(value,b.format,"\n\n".join(s["text"] for s in source["payload"]["segments"])),value)
        if b.kind=="verification":
            row=verification.load(c,{"id":uid},b.resource_id)
            if row["owner"]!=uid:
                fail(404,"Verification report not found.")
            value=verification.view(c,{"id":uid},row)
            value["correction_retest_runs"]=[verification.view(c,{"id":uid},verification.load(c,{"id":uid},x["id"])) for x in c.execute("SELECT id FROM speech_verification_runs WHERE owner=? AND parent=? ORDER BY created,id",(uid,row["id"])).fetchall()]
        elif b.kind=="experiment":
            row=c.execute("SELECT id,kind,report,input,created FROM experiments WHERE id=? AND owner=?",(b.resource_id,uid)).fetchone()
            if not row:
                fail(404,"Experiment not found.")
            value={**dict(row),"report":json.loads(row["report"]),"input":json.loads(row["input"]),"scope":"Stored experiment report; use controlled research and Beta Lab exports for additional measured audio evidence."}
            if row["kind"]=="pair":
                from ..debugger import diagnose_pair
                from ..research import status_for_runs
                value["controlled_evidence"]=diagnose_pair(c,uid,b.resource_id)
                value["actual_runs"]=status_for_runs(c,b.resource_id)
        elif b.kind=="release_report":
            value=release_detail(c,uid,b.resource_id)
        elif b.kind=="comparison":
            value=None
        else:
            fail(422,"Unsupported document resource.")
    if b.kind=="comparison":
        value=comparison.detail(db,uid,b.resource_id,b.version)
    return (*document(value,b.format),value)


def prepare_audio(db,settings,uid,b,temp):
    with db.connect() as c:
        if b.kind=="edition":
            e,_,_,role=editions.edition(c,uid,b.resource_id)
            if role!="owner":
                fail(404,"Edition not found.")
            _,g=editions.generation(c,e,b.generation_id)
            if g["status"]!="completed" or not g["assembled_asset"]:
                fail(409,"No completed edition recording.")
            row=audio.owned(c,uid,g["assembled_asset"],e["workspace"])
        else:
            row=audio.owned(c,uid,b.resource_id)
            g=None
        if row["size"] > media.MAX_FILE:
            fail(413,"Input recording exceeds 64 MiB; use the library original download.")
        audio.verify_version(c,row)
        if b.end_ms is not None and b.end_ms > row["duration_ms"]:
            fail(422,"Selected region exceeds source duration.")
        raw_path=temp/"source"
        audio.materialize(c,row["original"],raw_path)
        payload={"asset_id":row["id"],"workspace_id":row["workspace"],"source_sha256":row["checksum"],"source_type":row["source_type"],"declared_source":row["declared_source"],"asset_version":row["version"],"duration_ms":row["duration_ms"],"parent":row["parent"],"source_ref":row["source_ref"],"generation_id":g["id"] if g else None,"region_ms":[b.start_ms,b.end_ms] if b.end_ms is not None else None,"disclosure":"Processed derivative; not original source evidence." if row["source_type"]=="processed" else "AI-generated narration." if row["declared_source"]=="ai_generated" else None}
    path,ext,mime=media.convert(settings,raw_path,temp/"converted",b.format,b.start_ms,b.end_ms)
    return path,ext,mime,payload


def save_export(c,uid,kind,resource,fmt,path,ext,mime,manifest):
    size,checksum=file_hash(media.limited(path))
    n,total=c.execute("SELECT count(*),coalesce(sum(f.size),0) FROM production_exports e JOIN production_export_files f ON e.file_id=f.id WHERE e.owner=?",(uid,)).fetchone()
    if n>=MAX_COUNT or total+size>MAX_STORED_BYTES:
        fail(409,"Private export storage limit reached. Existing artifacts remain available.")
    eid=ident()
    body={"format":"shruti-private-export-v1","kind":kind,"resource":resource,"file_sha256":checksum,"size":size,"content":manifest,"scope":private_scope()}
    m=dumps(body)
    if len(m.encode())>MAX_DOC:
        fail(413,"Export manifest exceeds local limit.")
    rid=c.execute("INSERT INTO production_export_files(size,checksum,bytes) VALUES(?,?,zeroblob(?))",(size,checksum,size)).lastrowid
    actual=hashlib.sha256()
    written=0
    with c.blobopen("production_export_files","bytes",rid) as blob, path.open("rb") as source:
        while data:=source.read(CHUNK):
            blob.write(data);actual.update(data);written+=len(data)
    if written!=size or actual.hexdigest()!=checksum:
        fail(409,"Export bytes changed before persistence.")
    filename=f"shruti-{kind}-{eid}.{ext}"
    c.execute("INSERT INTO production_exports VALUES(?,?,?,?,?,?,?,?,?,?,?)",(eid,uid,kind,resource,fmt,filename,mime,rid,m,digest(m),now()))
    return export_detail(c,uid,eid)


def create_export(db,settings,uid,b: Export):
    if not SLOT.acquire(False):
        fail(429,"Production export worker busy.")
    try:
        with tempfile.TemporaryDirectory(prefix="shruti-export-") as d:
            temp=Path(d)
            if b.kind in ("audio","edition"):
                path,ext,mime,manifest=prepare_audio(db,settings,uid,b,temp)
            else:
                raw,mime,value=prepare_document(db,uid,b)
                path=temp/"document";path.write_bytes(raw)
                ext=b.format
                manifest={"source_document_sha256":digest(dumps(value)),"requested_version":b.version,"content_type":mime}
            with db.connect(write=True) as c:
                return save_export(c,uid,b.kind,b.resource_id,b.format,path,ext,mime,manifest)
    finally:
        SLOT.release()


def export_row(c,uid,eid):
    r=c.execute("SELECT e.*, f.size, f.checksum FROM production_exports e JOIN production_export_files f ON e.file_id=f.id WHERE e.id=? AND e.owner=?",(eid,uid)).fetchone()
    if not r:
        fail(404,"Private export not found.")
    manifest=checked(r["manifest"],r["manifest_sha"])
    if manifest["file_sha256"]!=r["checksum"] or manifest["size"]!=r["size"] or manifest["kind"]!=r["kind"] or manifest["resource"]!=r["resource"]:
        fail(409,"Export manifest and stored file metadata disagree.")
    return r,manifest


def export_detail(c,uid,eid):
    r,m=export_row(c,uid,eid)
    return {k:r[k] for k in ("id","kind","resource","format","filename","mime","created","size","checksum")} | {"manifest":m,"manifest_sha256":r["manifest_sha"],"download_url":"/api/v1/exports/"+eid+"/download"}


def exports(c,uid):
    ids=c.execute("SELECT id FROM production_exports WHERE owner=? ORDER BY created DESC,id LIMIT 200",(uid,)).fetchall()
    return {"items":[export_detail(c,uid,x["id"]) for x in ids]}


def download(db,uid,eid):
    # Spool and check all stored bytes before sending response headers.
    if not DOWNLOAD_SLOTS.acquire(False):
        fail(429,"Private artifact download capacity reached.")
    try:
        tmp=tempfile.TemporaryDirectory(prefix="shruti-download-")
    except BaseException:
        DOWNLOAD_SLOTS.release()
        raise
    path=Path(tmp.name)/"artifact"
    cleaned = False
    def cleanup():
        nonlocal cleaned
        if cleaned:
            return
        cleaned=True
        try:
            tmp.cleanup()
        finally:
            DOWNLOAD_SLOTS.release()
    try:
        with db.connect() as c:
            row,manifest=export_row(c,uid,eid)
            actual=hashlib.sha256();n=0
            with c.blobopen("production_export_files","bytes",row["file_id"],readonly=True) as b,path.open("wb") as out:
                while chunk:=b.read(CHUNK):
                    out.write(chunk);actual.update(chunk);n+=len(chunk)
            if n!=row["size"] or actual.hexdigest()!=row["checksum"]:
                fail(409,"Stored export bytes failed integrity check.")
        def chunks():
            try:
                with path.open("rb") as f:
                    while data:=f.read(CHUNK):
                        yield data
            finally:
                cleanup()
        return StreamingResponse(chunks(),media_type=row["mime"],headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff","Content-Disposition":f'attachment; filename="{row["filename"]}"',"Content-Length":str(n),"X-Shruti-Artifact-Sha256":row["checksum"]},background=BackgroundTask(cleanup))
    except BaseException:
        cleanup();raise


class Package:
    def __init__(self,z):
        self.z=z;self.entries=[];self.total=0

    def write(self,name,raw):
        if not raw or len(raw)+self.total>media.MAX_FILE:
            fail(413,"Production package exceeds uncompressed size limit or contains empty content.")
        self.z.writestr(name,raw)
        self.total+=len(raw)
        self.entries.append({"path":name,"sha256":digest(raw),"size":len(raw)})

    def file(self,name,path):
        n,h=file_hash(media.limited(path))
        if n+self.total>media.MAX_FILE:
            fail(413,"Production package exceeds uncompressed size limit.")
        self.z.write(path,name)
        self.total+=n
        self.entries.append({"path":name,"sha256":h,"size":n})


def package_release(c,uid,settings,manifest,path,temp):
    sid=manifest["story_id"]
    with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        pack=Package(z)
        pack.write("source/approved-source.json",json_bytes({"source":manifest["source"],"approval":manifest["source_approval"],"version":manifest["source_version"],"checksum":manifest["source_sha256"]}))
        pack.write("source/approved-source.txt",txt("\n\n".join(s["text"] for s in manifest["source"]["segments"])))
        for idx,e in enumerate(manifest["editions"],1):
            # Use only internally generated archive paths: language codes come from
            # configured story target locales, never uploaded filenames or article text.
            lang=e["language"]
            if not re.fullmatch(r"[A-Za-z0-9-]{2,24}",lang):
                fail(409,"Invalid configured language code.")
            base=f"editions/{idx:02d}-{lang}/"
            pack.write(base+"verification.json",json_bytes(e))
            if e["kind"]=="generated_edition":
                a=audio.owned(c,uid,e["audio"]["asset_id"])
                audio.verify_version(c,a)
                if a["checksum"]!=e["audio"]["sha256"] or a["size"]>media.MAX_FILE:
                    fail(409,"Edition audio bytes or limits changed.")
                original=temp/f"edition-{idx}"
                audio.materialize(c,a["original"],original)
                encoded,ext,_=media.convert(settings,original,temp/f"edition-{idx}.wav","original")
                pack.file(base+"narration."+ext,encoded)
                pack.write(base+"approved-script.txt",txt("\n\n".join(s["script"] for s in e["scripts"])))
                revision=e["transcript"]["revision"]
                pack.write(base+"transcript.txt",txt(revision["text"]))
                pack.write(base+"transcript.json",json_bytes(e["transcript"]))
                for fmt in ("srt","vtt"):
                    try:
                        text,_=tx.export(revision,e["transcript"]["duration_ms"],fmt)
                    except HTTPException as ex:
                        if ex.status_code!=422:raise
                        continue
                    pack.write(base+"transcript."+fmt,txt(text))
            else:
                paths=[]
                for n,part in enumerate(e["segments"],1):
                    raw,_=production.asset_bytes(c,production.get_asset(c,sid,part["asset_id"]))
                    if digest(raw)!=part["audio_sha256"]:
                        fail(409,"Approved newsroom audio digest changed.")
                    pack.write(base+f"segments/{n:03d}.wav",raw)
                    p=temp/f"segment-{idx}-{n}.wav";p.write_bytes(raw);paths.append(p)
                # Actual legacy WAV concatenation; incompatible PCM sets should
                # retain individual tracks instead of blocking the entire release.
                try:
                    combined=media.concatenate(settings,paths,temp/f"combined-{idx}.wav")
                except HTTPException as ex:
                    if ex.status_code!=409:raise
                else:
                    pack.file(base+"narration.wav",combined)
                pack.write(base+"approved-script.txt",txt("\n\n".join(s["script"] for s in e["segments"])))
                pack.write(base+"transcript.txt",txt("\n\n".join(s["screen"]["transcript"] for s in e["segments"])))
                pack.write(base+"transcript.json",json_bytes([s["screen"] for s in e["segments"]]))
            pack.write(base+"DISCLOSURE.txt",txt(e["disclosure"]))
        pack.write("DISCLOSURE.txt",txt(private_scope()+"\n\n"+"\n".join(manifest["limitations"]) + "\n\nSynthetic narration present: "+str(manifest["synthetic_audio_present"])))
        pack.write("manifest.json",json_bytes({"approval_checksum":digest(dumps(manifest)),"manifest":manifest,"files":pack.entries}))
    return media.limited(path)


def release_detail(c,uid,rid):
    row=owned_release(c,uid,rid)
    manifest=checked(row["manifest"],row["checksum"])
    # A later output for the same selected languages supersedes the earlier package;
    # whole-story corrections may separately make it stale.
    superseded=c.execute("SELECT id FROM production_releases WHERE supersedes=? ORDER BY ordinal DESC LIMIT 1",(rid,)).fetchone()
    try:
        current = release_plan(c,uid,row["story"],json.loads(row["languages"]))
    except HTTPException as exc:
        if exc.status_code not in (409,422):raise
        current={"ready":False,"approval_checksum":None}
    return {"id":rid,"story_id":row["story"],"version":row["ordinal"],"source_version":row["source_version"],"created":row["created"],"approval_checksum":row["checksum"],"manifest":manifest,"supersedes":row["supersedes"],"superseded_by":superseded[0] if superseded else None,"stale":not current["ready"] or current["approval_checksum"]!=row["checksum"],"stale_scope":"Historical package retained. Previously downloaded copies cannot be recalled.","artifact":export_detail(c,uid,row["export_id"]),"download_url":"/api/v1/releases/"+rid+"/download"}


def create_release(db,settings,uid,sid,b: Release):
    if not SLOT.acquire(False):
        fail(429,"Production export worker busy.")
    try:
        with tempfile.TemporaryDirectory(prefix="shruti-production-") as folder:
            temp=Path(folder)
            with db.connect() as c:
                c.execute("BEGIN")
                plan=release_plan(c,uid,sid,b.languages)
                if not plan["ready"] or plan["approval_checksum"]!=b.approval_checksum:
                    fail(409,"Release is not ready or the approved manifest has changed.")
                previous=c.execute("SELECT id FROM production_releases WHERE story=? AND checksum=?",(sid,b.approval_checksum)).fetchone()
                if previous:
                    return release_detail(c,uid,previous["id"])
                path=package_release(c,uid,settings,plan["manifest"],temp/"release.zip",temp)
            with db.connect(write=True) as c:
                fresh=release_plan(c,uid,sid,b.languages)
                if not fresh["ready"] or fresh["approval_checksum"]!=b.approval_checksum:
                    fail(409,"Editorial evidence changed while package was being assembled.")
                existing=c.execute("SELECT id FROM production_releases WHERE story=? AND checksum=?",(sid,b.approval_checksum)).fetchone()
                if existing:
                    return release_detail(c,uid,existing["id"])
                rid=ident()
                n=c.execute("SELECT coalesce(max(ordinal),0)+1 FROM production_releases WHERE story=?",(sid,)).fetchone()[0]
                langs=dumps(plan["languages"])
                previous=c.execute("SELECT id FROM production_releases WHERE story=? AND languages=? ORDER BY ordinal DESC LIMIT 1",(sid,langs)).fetchone()
                artifact=save_export(c,uid,"release",rid,"zip",path,"zip","application/zip",{"approval_checksum":b.approval_checksum,"source_sha256":plan["manifest"]["source_sha256"],"story_id":sid,"languages":plan["languages"]})
                c.execute("INSERT INTO production_releases VALUES(?,?,?,?,?,?,?,?,?,?,?)",(rid,uid,sid,plan["manifest"]["source_version"],n,langs,dumps(plan["manifest"]),b.approval_checksum,artifact["id"],previous["id"] if previous else None,now()))
                news.event(c,sid,uid,"production_package_created",rid,{"ordinal":n,"manifest_sha256":b.approval_checksum,"artifact_sha256":artifact["checksum"]})
                return release_detail(c,uid,rid)
    finally:
        SLOT.release()


def release_history(c,uid,sid):
    news.access(c,uid,sid,{"owner"},mutable=False)
    rows=c.execute("SELECT id,ordinal,source_version,languages,checksum,created,supersedes,export_id FROM production_releases WHERE story=? AND owner=? ORDER BY ordinal DESC",(sid,uid)).fetchall()
    return {"items":[{"id":r["id"],"version":r["ordinal"],"source_version":r["source_version"],"languages":json.loads(r["languages"]),"approval_checksum":r["checksum"],"created":r["created"],"supersedes":r["supersedes"],"download_url":"/api/v1/releases/"+r["id"]+"/download"} for r in rows]}
