"""Dataset curation over retained library bytes; no audio duplication."""
import csv
import io
import json
from pathlib import Path
import wave

from fastapi import HTTPException

from ..audio_library.store import owned, verify_version
from ..db import digest, dumps, ident, now
from ..foundation.assets import workspace
from ..transcription import versions
from .contracts import Entry, FileBatch

MAX_ITEMS = 100
MAX_METADATA_BYTES = 2 * 1024 * 1024


def dataset(c, uid, did):
    row = c.execute("SELECT * FROM atlas_datasets WHERE id=? AND owner=?", (did, uid)).fetchone()
    if not row:
        raise HTTPException(404, "Dataset not found.")
    return dict(row)


def metadata(c, uid, body):
    value = body.model_dump(exclude={"workspace_id", "project_id"})
    if any(not t.strip() or len(t)>80 for t in value["tags"]):
        raise HTTPException(422,"Tags must contain 1–80 characters.")
    if body.project_id and not c.execute("SELECT 1 FROM projects WHERE id=? AND owner=?", (body.project_id,uid)).fetchone():
        raise HTTPException(404,"Project not found.")
    return value


def create(c, uid, body):
    workspace(c,uid,body.workspace_id)
    if c.execute("SELECT COUNT(*) FROM atlas_datasets WHERE owner=?",(uid,)).fetchone()[0]>=100:
        raise HTTPException(409,"Private dataset count limit reached.")
    info=metadata(c,uid,body)
    did=ident()
    c.execute("INSERT INTO atlas_datasets VALUES(?,?,?,?,?,?,?)",(did,uid,body.workspace_id,body.project_id,dumps(info),now(),now()))
    return detail(c,dataset(c,uid,did))


def update(c, uid, did, body):
    row=dataset(c,uid,did)
    info=metadata(c,uid,body)
    c.execute("UPDATE atlas_datasets SET metadata=?,project_id=?,updated=? WHERE id=?",(dumps(info),body.project_id,now(),did))
    return detail(c,dataset(c,uid,row["id"]))


def parse_file(content, name):
    if len(content)>MAX_METADATA_BYTES:
        raise HTTPException(413,"Metadata import exceeds 2 MiB.")
    try:
        decoded=content.decode("utf-8-sig")
        suffix=Path(name).suffix.lower()
        if suffix==".json":
            parsed=json.loads(decoded)
            items=parsed["items"] if isinstance(parsed,dict) else parsed
        elif suffix==".csv":
            reader=csv.DictReader(io.StringIO(decoded))
            if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames):
                raise ValueError("Unique CSV header names are required.")
            items=[]
            for row in reader:
                if None in row:
                    raise ValueError("Unexpected CSV columns.")
                normalized={k:v for k,v in row.items() if v not in (None,"")}
                if "tags" in normalized:
                    normalized["tags"]=[v.strip() for v in normalized["tags"].split(";") if v.strip()]
                items.append(normalized)
                if len(items)>MAX_ITEMS:
                    raise ValueError("At most 100 entries per import.")
        else:
            raise ValueError("Choose UTF-8 CSV or JSON metadata.")
        return FileBatch.model_validate({"items":items})
    except (ValueError,KeyError,TypeError,csv.Error,UnicodeError,RecursionError):
        raise HTTPException(422,"Invalid metadata. Use supported entry fields and exact owned asset IDs.") from None


def add(c,uid,row,batch):
    did=row["id"]
    current=c.execute("SELECT COUNT(*) FROM atlas_dataset_files WHERE dataset_id=?",(did,)).fetchone()[0]
    supplied=set()
    for item in batch.items:
        aid=item.asset_id
        if aid in supplied:
            raise HTTPException(422,"Duplicate asset ID in import batch.")
        supplied.add(aid)
        a=owned(c,uid,aid,row["workspace"])
        version=None
        if item.transcript_id:
            t,req=versions.verified_source(c,uid,item.transcript_id)
            if req["source_asset"]!=aid or req["workspace"]!=row["workspace"]:
                raise HTTPException(422,"Transcript belongs to another audio asset.")
            version=versions.revision(c,t,item.transcript_version)
        old=c.execute("SELECT id FROM atlas_dataset_files WHERE dataset_id=? AND asset_id=?",(did,aid)).fetchone()
        payload=item.model_dump()
        payload["audio_checksum"]=a["checksum"]
        payload["audio_version"]=a["version"]
        payload["transcript_checksum"]=version["checksum"] if version else None
        if old:
            c.execute("UPDATE atlas_dataset_files SET payload=?,transcript_version_id=?,updated=? WHERE id=?",(dumps(payload),version["id"] if version else None,now(),old["id"]))
        else:
            current+=1
            if current>MAX_ITEMS:
                raise HTTPException(422,"At most 100 recordings per dataset.")
            c.execute("INSERT INTO atlas_dataset_files VALUES(?,?,?,?,?,?,?,?,?)",(ident(),did,uid,row["workspace"],aid,version["id"] if version else None,dumps(payload),now(),now()))
    c.execute("UPDATE atlas_datasets SET updated=? WHERE id=?",(now(),did))
    return detail(c,dataset(c,uid,did))


def links(aid):
    return {"stream":f"/api/v1/audio/{aid}/stream","download":f"/api/v1/audio/{aid}/download","anatomy":f"/labs/anatomy?asset={aid}","comparison":f"/labs/comparison?asset={aid}","stress":f"/labs/stress?asset={aid}"}


def build_manifest(c,row,validate=False):
    info=json.loads(row["metadata"])
    files=[];issues=[];seen=set()
    def issue(aid, code):
        issues.append({"asset_id":aid,"code":code})
    for f in c.execute("SELECT * FROM atlas_dataset_files WHERE dataset_id=? ORDER BY asset_id",(row["id"],)):
        p=json.loads(f["payload"]);aid=f["asset_id"]
        try:
            a=owned(c,row["owner"],aid,row["workspace"])
        except HTTPException:
            issue(aid,"missing_audio")
            continue
        entry={**p,"display_name":a["display_name"],"filename":a["filename"],"mime":a["mime"],"duration_ms":a["duration_ms"],"sample_rate":a["sample_rate"],"channels":a["channels"],"size":a["size"],"audio_checksum":p["audio_checksum"],"analysis_checksum":a["analysis_checksum"],"library_version":a["version"],"links":links(aid)}
        if validate:
            try:
                verify_version(c,a)
                with c.blobopen("library_media","bytes",a["analysis"],readonly=True) as blob:
                    with wave.open(blob,"rb") as wav:
                        if wav.getframerate()!=16000 or wav.getnchannels()!=1 or wav.getsampwidth()!=2 or abs(round(wav.getnframes()*1000/16000)-a["duration_ms"])>1:
                            raise ValueError("Invalid analysis PCM metadata.")
            except (HTTPException,ValueError,wave.Error,EOFError):
                issue(aid,"invalid_media_or_checksum")
            if a["checksum"]!=p["audio_checksum"] or a["version"]!=p["audio_version"]:
                issue(aid,"audio_version_mismatch")
            if a["checksum"] in seen:
                issue(aid,"duplicate_checksum")
            seen.add(a["checksum"])
            if not a["rights_confirmed"] or not (p["license"] or info["license"]).strip() or not (p["consent"] or info["consent"] or a["consent"]).strip():
                issue(aid,"missing_usage_rights")
            for key in ("duration_ms","sample_rate","channels"):
                expected=p.get("declared_"+key)
                if expected is not None and expected!=a[key]:
                    issue(aid,"metadata_mismatch:"+key)
            start,end=p["start_ms"],p["end_ms"]
            if (start is None)!=(end is None) or (start is not None and (end<=start or end>a["duration_ms"])):
                issue(aid,"invalid_timestamp_range")
        if p["transcript_id"]:
            try:
                t,req=versions.verified_source(c,row["owner"],p["transcript_id"])
                version=versions.revision(c,t,p["transcript_version"])
                if req["source_asset"]!=aid or version["id"]!=f["transcript_version_id"] or version["checksum"]!=p["transcript_checksum"]:
                    raise HTTPException(409,"Transcript does not match pinned version.")
                entry["transcript_text"]=version["text"]
                entry["transcript_language"]=version["language"]
                entry["transcript_cues"]=version["cues"]
                entry["transcript_words"]=version["words"]
                if validate:
                    if (p["language"] or info["language"]) and version["language"] and (p["language"] or info["language"])!=version["language"]:
                        issue(aid,"metadata_mismatch:language")
                    for timed in (version["cues"],version["words"]):
                        prev=-1
                        for cue in timed:
                            start=cue.get("start_ms");end=cue.get("end_ms")
                            if start is None and end is None:
                                continue
                            if start is None or end is None or start<prev or start<0 or end<start or end>a["duration_ms"]:
                                issue(aid,"invalid_transcript_timestamp")
                                break
                            prev=start
            except HTTPException:
                issue(aid,"invalid_transcript_version")
        if validate and not entry.get("transcript_text","").strip():
            issue(aid,"missing_transcript")
        files.append(entry)
    if validate and not files:
        issue(None,"empty_dataset")
    return {"dataset_id":row["id"],"workspace_id":row["workspace"],"project_id":row["project_id"],"metadata":info,"files":files,"issues":issues,"validation":"checksums and retained metadata checked" if validate else "not validated","visibility":"private"}


def detail(c,row):
    return {**build_manifest(c,row),"created":row["created"],"updated":row["updated"],"versions":[dict(r) for r in c.execute("SELECT version,id,checksum,created FROM atlas_dataset_versions WHERE dataset_id=? ORDER BY version DESC",(row["id"],))]}


def snapshot(c,row):
    result=build_manifest(c,row,True)
    raw=dumps(result)
    if len(raw.encode())>8*1024*1024:
        raise HTTPException(413,"Dataset manifest exceeds snapshot size limit.")
    sha=digest(raw)
    previous=c.execute("SELECT version,id,checksum FROM atlas_dataset_versions WHERE dataset_id=? ORDER BY version DESC LIMIT 1",(row["id"],)).fetchone()
    if previous and previous["checksum"]==sha:
        return {"version":previous["version"],"id":previous["id"],"checksum":sha,"manifest":result}
    vid=ident();number=(previous["version"]+1) if previous else 1
    if number>100:
        raise HTTPException(409,"Dataset version limit reached.")
    c.execute("INSERT INTO atlas_dataset_versions VALUES(?,?,?,?,?,?)",(vid,row["id"],number,raw,sha,now()))
    for f in c.execute("SELECT asset_id,transcript_version_id FROM atlas_dataset_files WHERE dataset_id=?",(row["id"],)):
        c.execute("INSERT INTO atlas_dataset_version_files VALUES(?,?,?)",(vid,f["asset_id"],f["transcript_version_id"]))
    return {"version":number,"id":vid,"checksum":sha,"manifest":result}


def saved(c,row,number):
    r=c.execute("SELECT * FROM atlas_dataset_versions WHERE dataset_id=? AND version=?",(row["id"],number)).fetchone()
    if not r:
        raise HTTPException(404,"Dataset version not found.")
    if digest(r["manifest"])!=r["checksum"]:
        raise HTTPException(409,"Dataset manifest integrity mismatch.")
    return {"version":number,"id":r["id"],"checksum":r["checksum"],"manifest":json.loads(r["manifest"])}


def diff(c,row,a,b):
    left=saved(c,row,a)["manifest"];right=saved(c,row,b)["manifest"]
    l={x["asset_id"]:x for x in left["files"]};r={x["asset_id"]:x for x in right["files"]}
    return {"from_version":a,"to_version":b,"added":sorted(r.keys()-l.keys()),"removed":sorted(l.keys()-r.keys()),"changed":sorted(k for k in l.keys()&r.keys() if l[k]!=r[k]),"metadata_changed":left["metadata"]!=right["metadata"] or left["project_id"]!=right["project_id"]}
