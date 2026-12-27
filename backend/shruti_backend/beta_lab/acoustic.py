"""Explicit, zero-credit acoustic measurements of exact real beta recordings."""
from __future__ import annotations

import threading

from ..audio_library import store
from ..comparison_lab.contracts import Input, Run
from ..comparison_lab import service as comparison
from ..db import digest, dumps, ident, now
from ..voice_anatomy.service import analyze_asset
from .service import checked, fail, owned_run, trial_rows

SLOTS = threading.BoundedSemaphore(1)


def _selected(c, uid, rid, body):
    row=owned_run(c,uid,rid)
    m=checked(row["manifest"],row["checksum"])
    selected={}
    for t in trial_rows(c,rid):
        plan=m["trials"][t["ordinal"]]
        if t["trial_key"]!=plan["trial_key"]:
            fail(409,"Beta trial manifest changed.")
        if plan["pair_key"]!=body.pair_key or plan["repeat"]!=body.repeat:
            continue
        if not t["audio_asset"] or not t["generation_id"] or plan["side"] not in ("baseline","variant"):
            fail(422,"Acoustic comparison requires both actual assembled generated recordings.")
        asset=store.owned(c,uid,t["audio_asset"],row["workspace"]);store.verify_version(c,asset)
        generation=c.execute("""SELECT assembled_asset FROM studio_generations
                               WHERE id=? AND owner=? AND workspace=?""",
                             (t["generation_id"],uid,row["workspace"])).fetchone()
        if not generation or generation["assembled_asset"]!=asset["id"]:
            fail(409,"Beta acoustic source must be the exact assembled generation.")
        evidence=checked(t["evidence"],t["evidence_sha"]) if t["evidence"] else None
        if evidence and evidence["audio_sha256"]!=asset["checksum"]:
            fail(409,"Beta acoustic evidence audio changed.")
        transcript_id=evidence["transcript_id"] if evidence else None
        transcript_version=evidence["transcript_revision"]["version"] if evidence else None
        tr=comparison.exact_transcript(c,uid,asset,transcript_id,transcript_version)
        if evidence and tr["checksum"]!=evidence["transcript_revision"]["checksum"]:
            fail(409,"Beta acoustic transcript pin changed.")
        selected[plan["side"]]={"trial_id":t["id"],"asset_id":asset["id"],"audio_sha":asset["checksum"],
                                "analysis_audio_sha":asset["analysis_checksum"],"transcript_id":transcript_id,
                                "transcript_version":transcript_version,"transcript_checksum":tr["checksum"] if tr else None,
                                "text":plan["condition"]["text"]}
    if set(selected)!={"baseline","variant"}:
        fail(404,"Exact beta trial pair not found.")
    return row,selected


def _checked_result(c,row):
    p=checked(row["payload"],row["payload_sha"])
    if p["run_id"]!=row["run_id"] or p["pair_key"]!=row["pair_key"] or p["repeat"]!=row["repeat"]:
        fail(409,"Acoustic result provenance changed.")
    if row["comparison_id"]:
        if p.get("comparison_id")!=row["comparison_id"]:
            fail(409,"Acoustic comparison pointer changed.")
        q=c.execute("SELECT payload_sha FROM comparison_lab_reports WHERE id=?",(row["comparison_id"],)).fetchone()
        if not q or q["payload_sha"]!=p["comparison_checksum"]:
            fail(409,"Acoustic comparison evidence unavailable.")
    return {"id":row["id"],"checksum":row["payload_sha"],"created":row["created"],**p}


def list_for_run(c,uid,rid):
    owned_run(c,uid,rid)
    return [_checked_result(c,r) for r in c.execute(
        """SELECT * FROM beta_acoustic_reports WHERE run_id=? ORDER BY pair_key,repeat""",(rid,)
    )]


def measure(db,settings,uid,rid,body):
    # Reuse immutable comparison/analysis IDs on repeat reads. One local
    # operation at a time; no provider calls or request reservations.
    if not SLOTS.acquire(blocking=False):
        fail(429,"Local beta acoustic measurement busy.")
    try:
        with db.connect() as c:
            row,selected=_selected(c,uid,rid,body)
            old=c.execute("""SELECT * FROM beta_acoustic_reports WHERE run_id=? AND pair_key=?
                            AND repeat=?""",(rid,body.pair_key,body.repeat)).fetchone()
            if old:
                return _checked_result(c,old)
        ordered=[selected[side] for side in ("baseline","variant")]
        common_text=ordered[0]["text"]==ordered[1]["text"]
        dat={"run_id":rid,"manifest_checksum":row["checksum"],"pair_key":body.pair_key,"repeat":body.repeat,
             "source_trials":selected,"comparison_id":None,"comparison_checksum":None,
             "scope":"Measured acoustic observations only; not a naturalness score or confirmed speech correctness."}
        if ordered[0]["audio_sha"]==ordered[1]["audio_sha"]:
            # Identical audio cannot establish independent perceptual differences.
            # Analyze both exact trial references without creating a disallowed
            # independent-comparison artifact.
            pins=[]
            for t in ordered:
                a=analyze_asset(db,settings,uid,t["asset_id"],
                    transcript_id=t["transcript_id"],transcript_version=t["transcript_version"])
                pins.append({"id":a["id"],"algorithm_version":a["algorithm_version"],"payload_checksum":a["payload_checksum"],
                             "summary":a["summary"]})
            dat.update(status="identical_original_bytes",analyses=pins,acoustic={},
                       note="Identical original audio bytes; descriptive analysis retained without implying an independent acoustic difference.")
        else:
            report=comparison.snapshot(db,settings,uid,Run(
                title=f"Beta acoustic {body.pair_key} repeat {body.repeat}",
                mode="baseline_variant",same_text_confirmed=common_text,
                notes="Exact beta trial inputs; local measurement only.",
                inputs=[Input(asset_id=t["asset_id"],transcript_id=t["transcript_id"],
                              transcript_version=t["transcript_version"]) for t in ordered]))
            dat.update(status="measured",comparison_id=report["id"],comparison_checksum=report["report_checksum"],
                       analyses=[{"id":p["analysis_id"],"algorithm_version":p["algorithm_version"],
                                  "summary":p["summary"],"analysis_checksum":p["analysis_checksum"]} for p in report["inputs"]],
                       acoustic=report["pairs"][0]["acoustic"])
        with db.connect(write=True) as c:
            current,again=_selected(c,uid,rid,body)
            if current["checksum"]!=row["checksum"] or again!=selected:
                fail(409,"Acoustic trial pins changed while measuring; rerun with current evidence.")
            old=c.execute("""SELECT * FROM beta_acoustic_reports WHERE run_id=? AND pair_key=?
                            AND repeat=?""",(rid,body.pair_key,body.repeat)).fetchone()
            if old:
                return _checked_result(c,old)
            iid=ident();raw=dumps(dat)
            c.execute("INSERT INTO beta_acoustic_reports VALUES(?,?,?,?,?,?,?,?)",(iid,rid,body.pair_key,body.repeat,dat["comparison_id"],raw,digest(raw),now()))
            return _checked_result(c,c.execute("SELECT * FROM beta_acoustic_reports WHERE id=?",(iid,)).fetchone())
    finally:
        SLOTS.release()
