"""Private, real-audio controlled listening with identity-masked labels.

This is not double blind: listeners may recognize a voice/content, and the
owner knows the candidate recordings. A distinct signed-in listener attests
independence; the software can observe media delivery, not actual listening.
"""
from __future__ import annotations

import json
import secrets
import time

from fastapi.responses import Response

from ..audio_library import store
from ..db import digest, dumps, ident, now
from .service import base_report, fail

MAX_SECONDS = 120
MAX_SESSIONS = 100
SESSION_SECONDS = 86400
PROTOCOL = "shruti-masked-ab-v1"
SCOPE = (
    "Separate authenticated listener; randomized source-hidden A/B labels. "
    "Audio delivery is not proof of hearing. Independence and listening are "
    "self-attested; recognition may unblind a listener. Raw subjective ratings "
    "only: no automatic naturalness score or statistical significance."
)


def checked(raw, sha):
    if not raw or digest(raw) != sha:
        fail(409, "Stored blind listening evidence integrity mismatch.")
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        fail(409, "Stored blind listening evidence invalid.")


def _preview(c, row, pinned, preview_id=None):
    q = c.execute(
        """SELECT id,metadata,metadata_sha,size,checksum,bytes
           FROM comparison_lab_previews WHERE owner=? AND comparison=? AND ordinal=?""",
        (row["owner"], row["comparison"], pinned["ordinal"]),
    ).fetchone()
    if not q or (preview_id and q["id"] != preview_id):
        fail(409, "A matching processed audition is not available for both selected recordings.")
    meta = checked(q["metadata"], q["metadata_sha"])
    raw = bytes(q["bytes"])
    if (
        meta.get("asset_id") != pinned["asset_id"]
        or meta.get("source_analysis_sha") != pinned["analysis_audio_checksum"]
        or len(raw) != q["size"] or digest(raw) != q["checksum"]
    ):
        fail(409, "Processed audition integrity mismatch.")
    return q, raw


def create(db, uid, cid, body):
    # Authorize sharing only the two explicit report inputs. No source/mapping
    # details, original filenames, transcripts, or reports are shared pre-review.
    token = secrets.token_urlsafe(32)
    with db.connect(write=True) as c:
        r, report = base_report(c, uid, cid)
        if c.execute("SELECT count(*) FROM comparison_blind_sessions WHERE owner=?",(uid,)).fetchone()[0] >= MAX_SESSIONS:
            fail(409, "Private blind-listening history limit reached.")
        by_id = {x["asset_id"]: x for x in report["inputs"]}
        if not set(body.asset_ids).issubset(by_id):
            fail(422, "Choose two recordings from this exact comparison.")
        mapped=[]
        for aid in body.asset_ids:
            p=by_id[aid]
            actual=store.owned(c,uid,aid,p["workspace_id"])
            if actual["duration_ms"] > MAX_SECONDS * 1000 or actual["analysis_size"] > 4*1024*1024:
                fail(422,"Use recordings up to two minutes; trim long recordings first.")
            item={"asset_id":aid,"ordinal":p["ordinal"],
                  "asset_sha":p["asset_checksum"],"analysis_sha":p["analysis_audio_checksum"],
                  "playback_sha":actual["analysis_checksum"],"preview_id":None,
                  "source_type":p["source_type"],"declared_source":p["declared_source"],
                  "source_label":p["display_name"]}
            if body.playback=="loudness_matched":
                prev,_raw=_preview(c,{"owner":uid,"comparison":cid},p)
                item.update(preview_id=prev["id"],playback_sha=prev["checksum"])
            mapped.append(item)
        # A/A condition by identical playback is intentionally ineligible for
        # a differential A/B naturalness study; a dedicated A/A calibration can
        # still be performed outside this feature.
        if mapped[0]["playback_sha"]==mapped[1]["playback_sha"]:
            fail(422,"Identical playback bytes are not a differential A/B pair.")
        secrets.SystemRandom().shuffle(mapped)
        # Salt commitment so a reviewer cannot reverse the two possible order
        # hashes from a known report. Only the opaque commitment is exposed.
        manifest={"protocol":PROTOCOL,"comparison_id":cid,"comparison_sha":r["payload_sha"],
                  "playback":body.playback,"nonce":secrets.token_urlsafe(24),
                  "clips":{slot:item for slot,item in zip(("A","B"),mapped)},
                  "rights_to_share_attested":True}
        iid=ident(); raw=dumps(manifest); expires=int(time.time())+SESSION_SECONDS
        c.execute("""INSERT INTO comparison_blind_sessions
          (id,comparison,owner,token_digest,expires,manifest,manifest_sha,created)
          VALUES(?,?,?,?,?,?,?,?)""",(iid,cid,uid,digest(token),expires,raw,digest(raw),now()))
        return {"id":iid,"invitation_code":token,"expires_at_unix":expires,
                "manifest_commitment":digest(raw),"scope":SCOPE}


def own(c,uid,iid):
    row = c.execute("SELECT * FROM comparison_blind_sessions WHERE id=? AND owner=?",(iid,uid)).fetchone()
    if not row:
        fail(404,"Listening session unavailable.")
    return dict(row)


def claimed(c,uid,iid):
    row = c.execute("""SELECT * FROM comparison_blind_sessions WHERE id=? AND reviewer=?
                    AND revoked=0 AND expires>?""",(iid,uid,int(time.time()))).fetchone()
    if not row:
        fail(404,"Listening session unavailable.")
    return dict(row)


def manifest(c,row,source=None):
    m=checked(row["manifest"],row["manifest_sha"])
    r,p=source or base_report(c,row["owner"],row["comparison"])
    if m.get("comparison_id")!=row["comparison"] or m.get("comparison_sha")!=r["payload_sha"]:
        fail(409,"Listening source comparison changed.")
    if set(m.get("clips",{}))!={"A","B"}:
        fail(409,"Listening order manifest invalid.")
    by_id={x["asset_id"]:x for x in p["inputs"]}
    for item in m["clips"].values():
        target=by_id.get(item["asset_id"])
        if not target or item["asset_sha"]!=target["asset_checksum"] or item["analysis_sha"]!=target["analysis_audio_checksum"] or item["ordinal"]!=target["ordinal"]:
            fail(409,"Listening source pin changed.")
    return m,by_id


def claim(db,uid,body):
    with db.connect(write=True) as c:
        row=c.execute("""SELECT * FROM comparison_blind_sessions WHERE token_digest=?
                         AND revoked=0 AND expires>?""",(digest(body.code),int(time.time()))).fetchone()
        if not row or (row["reviewer"] and row["reviewer"]!=uid):
            fail(404,"Listening invitation unavailable.")
        if row["owner"]==uid:
            fail(403,"Comparison owner cannot claim the distinct listener invitation.")
        manifest(c,dict(row))
        c.execute("UPDATE comparison_blind_sessions SET reviewer=? WHERE id=?",(uid,row["id"]))
        return reviewer_view(c,claimed(c,uid,row["id"]))


def _review(row):
    if row["review"] is None:
        return None
    p=checked(row["review"],row["review_sha"])
    if p.get("manifest_commitment")!=row["manifest_sha"] or p.get("reviewer")!=row["reviewer"]:
        fail(409,"Listening review provenance mismatch.")
    return p


def reviewer_view(c,row):
    m,_=manifest(c,row)
    p=_review(row)
    result={"id":row["id"],"manifest_commitment":row["manifest_sha"],"exists":True,"expires_at_unix":row["expires"],
            "playback":m["playback"],"submitted":bool(p),"served":{"A":bool(row["served_a"]),"B":bool(row["served_b"])},
            "clips":[{"slot":slot,"audio_url":f"/api/v1/comparison/blind/{row['id']}/audio/{slot}"} for slot in ("A","B")],
            "scope":SCOPE}
    if p:
        result.update(review=p,review_checksum=row["review_sha"],revealed_manifest=m,
                      eligibility="unblinded" if p["saw_source_mapping_early"] else "masked_order_attested")
    return result


def detail(db,uid,iid):
    with db.connect() as c:
        return reviewer_view(c,claimed(c,uid,iid))


def playback(db,uid,iid,slot,request):
    with db.connect(write=True) as c:
        row=claimed(c,uid,iid)
        m,by_id=manifest(c,row);p=m["clips"][slot]
        asset=store.owned(c,row["owner"],p["asset_id"],by_id[p["asset_id"]]["workspace_id"])
        if m["playback"]=="loudness_matched":
            preview,raw=_preview(c,row,by_id[p["asset_id"]],p["preview_id"])
            if preview["checksum"]!=p["playback_sha"]:
                fail(409,"Masked audition bytes changed.")
        else:
            store.verify_version(c,asset)
            if asset["analysis_checksum"]!=p["playback_sha"] or asset["analysis_size"]>4*1024*1024:
                fail(409,"Masked audio pin changed.")
            with c.blobopen("library_media","bytes",asset["analysis"],readonly=True) as blob:
                raw=blob.read()
            if len(raw)!=asset["analysis_size"] or digest(raw)!=p["playback_sha"]:
                fail(409,"Masked playback integrity mismatch.")
        # No original asset identifiers, provenance, hashes or ETags exposed by
        # response headers. Identical playback content still may be recognized.
        start,end,status=store.parse_range(request.headers.get("range"),len(raw))
        if request.method=="GET":
            column="served_a" if slot=="A" else "served_b"
            c.execute(f"UPDATE comparison_blind_sessions SET {column}=coalesce({column},?) WHERE id=?",(now(),iid))
    headers={"Accept-Ranges":"bytes","Content-Length":str(end-start+1),
             "Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
             "Content-Disposition":f'inline; filename="clip-{slot}.wav"'}
    if status==206:
        headers["Content-Range"]=f"bytes {start}-{end}/{len(raw)}"
    return Response(raw[start:end+1] if request.method!="HEAD" else b"",status_code=status,
                    media_type="audio/wav",headers=headers)


def submit(db,uid,iid,body):
    with db.connect(write=True) as c:
        row=claimed(c,uid,iid)
        m,by_id=manifest(c,row)
        if row["review"] is not None:
            fail(409,"Listening review was already locked before reveal.")
        if not row["served_a"] or not row["served_b"]:
            fail(409,"Open both actual audio recordings before submitting.")
        if set(body.ratings)!={"A","B"}:
            fail(422,"Rate both exact anonymous clips.")
        # Verify optional gain-matched bytes have not changed before review.
        if m["playback"]=="loudness_matched":
            for p in m["clips"].values():
                prev,_raw=_preview(c,row,by_id[p["asset_id"]],p["preview_id"])
                if prev["checksum"]!=p["playback_sha"]:
                    fail(409,"Masked audition bytes changed.")
        payload={**body.model_dump(mode="json"),"manifest_commitment":row["manifest_sha"],
                 "reviewer":uid,"served_at":{"A":row["served_a"],"B":row["served_b"]},"submitted_at":now(),
                 "scope":SCOPE}
        serialized=dumps(payload)
        c.execute("""UPDATE comparison_blind_sessions SET review=?,review_sha=?,submitted=?
                  WHERE id=?""",(serialized,digest(serialized),payload["submitted_at"],iid))
        return reviewer_view(c,claimed(c,uid,iid))


def revoke(db,uid,cid,iid):
    with db.connect(write=True) as c:
        row=own(c,uid,iid)
        if row["comparison"]!=cid:
            fail(404,"Listening session unavailable.")
        c.execute("UPDATE comparison_blind_sessions SET revoked=1 WHERE id=?",(iid,))
        return {"id":iid,"revoked":True,"retains_submitted_evidence":bool(row["review"])}


def owner_history(c,uid,cid,source=None):
    source=source or base_report(c,uid,cid)
    result=[]
    rows=c.execute("""SELECT * FROM comparison_blind_sessions WHERE owner=? AND comparison=?
                   ORDER BY created DESC,id""",(uid,cid)).fetchall()
    for raw in rows:
        row=dict(raw);m,_=manifest(c,row,source);p=_review(row)
        status="submitted" if p else "revoked" if row["revoked"] else "expired" if row["expires"]<=int(time.time()) else "claimed" if row["reviewer"] else "invited"
        item={"id":row["id"],"status":status,"revoked":bool(row["revoked"]),"created":row["created"],
              "expires_at_unix":row["expires"],"playback":m["playback"],"manifest_commitment":row["manifest_sha"],
              "scope":SCOPE}
        if p:
            item.update(review=p,review_checksum=row["review_sha"],revealed_manifest=m,
                        eligibility="unblinded" if p["saw_source_mapping_early"] else "masked_order_attested")
        result.append(item)
    return result
