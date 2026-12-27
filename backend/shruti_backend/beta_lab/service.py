"""Use existing durable jobs; retain exact settings, paired trials and review provenance."""
import csv
import io
import json
from importlib.resources import files

from fastapi import HTTPException
from pydantic import ValidationError

from ..audio_library import store
from ..config import foundation_ready
from ..db import digest, dumps, ident, now
from ..foundation.assets import workspace
from ..foundation.jobs import cancel, configuration_digest, private_values, reserved_calls
from ..models import Assertion
from ..normalize import screen as pilot_screen
from ..pilot import assertions as pilot_assertions
from ..speech_verification.normalization import canonical, screen
from ..studio import service as studio
from ..studio.contracts import Create as Script
from ..transcription import service as asr, versions
from ..transcription.contracts import Plan as ASRPlan, Submit as ASRSubmit
from .contracts import Case, Suite

PROTOCOL = "shruti-paired-beta-v2"
ASR_MODEL = "saaras:v4"
ASR_MODE = "verbatim"
ASR_TIMING = "word"
ACTIVE = ("generating", "transcribing")
MAX_MANIFEST = 1024 * 1024
MAX_RUNS = 100
MAX_REQUESTS = 100


def fail(status, message):
    raise HTTPException(status, message)


def checked(text, checksum):
    if digest(text) != checksum:
        fail(409, "Stored beta evidence integrity mismatch.")
    return json.loads(text)


def owned_suite(c, uid, sid):
    row = c.execute("SELECT * FROM beta_suites WHERE id=? AND owner=?", (sid, uid)).fetchone()
    if not row:
        fail(404, "Beta suite not found.")
    return dict(row)


def owned_run(c, uid, rid):
    row = c.execute("SELECT * FROM beta_runs WHERE id=? AND owner=?", (rid, uid)).fetchone()
    if not row:
        fail(404, "Beta run not found.")
    return dict(row)


def suite_view(c, uid, sid):
    row = owned_suite(c, uid, sid)
    return {"id":sid,"checksum":row["checksum"],"created":row["created"],**checked(row["payload"],row["checksum"]),
            "runs":[dict(r) for r in c.execute("SELECT id,status,phase,checksum,created FROM beta_runs WHERE suite_id=? AND owner=? ORDER BY created DESC,id",(sid,uid))]}


def draft(title, model, language, voice, rate, condition):
    return {"title":title[:120],"model":model,"sample_rate":rate,
            "segments":[{"text":condition["text"],"language":language,"voice":voice,**condition["expression"]}],"glossary":[]}


def entries_for(settings, data, case, condition, voice):
    return studio.plan(settings, studio.verify_draft(settings, draft(
        "Beta "+case["key"],data["model"],data["language"],voice,data["sample_rate"],condition
    )))


def store_suite(c, settings, uid, data):
    workspace(c, uid, data["workspace_id"])
    if len(set(data["voices"]))!=len(data["voices"]) or any(len(v)>100 for v in data["voices"]):
        fail(422,"Choose distinct supported voices.")
    if len({case["key"] for case in data["cases"]})!=len(data["cases"]):
        fail(422,"Distinct case keys required.")
    if not any(v["applicable"] for case in data["cases"] for v in case["variants"]):
        fail(422,"At least one applicable variant required.")
    raw=dumps(data)
    if len(raw.encode())>MAX_MANIFEST or any(v in raw for v in private_values(settings)):
        fail(422,"Suite size limit or private server configuration rejected.")
    control_ids=set()
    for case in data["cases"]:
        for voice in data["voices"]:
            for condition in [case["baseline"],*[v for v in case["variants"] if v["applicable"]]]:
                entries_for(settings, data, case, condition, voice)
        # Numeric/identifier claims must not knowingly change across text variants.
        # Unresolved normalization remains visible to the human text reviewer;
        # name or quote equivalence may require language expertise.
        for condition in [case["baseline"],*[v for v in case["variants"] if v["applicable"]]]:
            for claim in case["expected"]:
                if claim["kind"] not in {"currency","number","date","time","percentage","measurement","identifier","statistic"}:
                    continue
                expected,unit=canonical(claim["value"],claim["kind"],case["date_order"])
                observed,other_unit=canonical(condition["bindings"][claim["key"]],claim["kind"],case["date_order"])
                if expected is not None and observed is not None and (expected!=observed or (other_unit and (claim["unit"] or unit) and other_unit!=(claim["unit"] or unit))):
                    fail(422,"A baseline or applicable variant changes a normalized expected value.")
        for control in case.get("controls",[]):
            row=store.owned(c,uid,control["asset_id"],data["workspace_id"])
            if row["declared_source"]!="human_reference":
                fail(422,"Evaluator controls require a consented human-reference asset.")
            store.verify_version(c,row)
            if control["asset_id"] in control_ids:
                fail(422,"Use separate recordings for evaluator controls.")
            control_ids.add(control["asset_id"])
    if c.execute("SELECT count(*) FROM beta_suites WHERE owner=?",(uid,)).fetchone()[0]>=100:
        fail(409,"Suite limit reached.")
    sid=ident()
    c.execute("INSERT INTO beta_suites VALUES(?,?,?,?,?,?,?)",(sid,uid,data["workspace_id"],data["title"],raw,digest(raw),now()))
    for aid in control_ids:
        c.execute("INSERT INTO beta_control_refs VALUES(?,?)",(sid,aid))
    return suite_view(c,uid,sid)


def create_suite(c,settings,uid,body):
    return store_suite(c,settings,uid,{**body.model_dump(mode="json"),"origin":"user_designed"})


def import_pilot(c,settings,uid,body):
    p=json.loads(files("shruti_backend.model_data").joinpath("pilot.json").read_text(encoding="utf-8"))
    # Do not include the held identifier case.
    permitted={v["id"]:v for v in p["cases"] if v["id"]!="P06" and isinstance(v.get("baseline"),str)}
    if not set(body.case_ids).issubset(permitted) or len(set(body.case_ids))!=len(body.case_ids):
        fail(422,"Choose distinct available pilot draft case IDs (P06 remains held).")
    cases=[]
    for cid in body.case_ids:
        v=permitted[cid]
        ex={"pace":1,"pitch":0,"loudness":1}
        def condition(text):
            return {"text":text,"bindings":{},"expression":ex}
        cases.append({"key":cid,"expected":[],"baseline":condition(v["baseline"]),
                      "variants":[{**condition(t),"category":k,"label":k,"applicable":True,"reason":""}
                                  for k,t in v["variants"].items() if isinstance(t,str) and t.strip()],
                      "controls":[],"date_order":"dmy",
                      "pilot_assertions":[a.model_dump(mode="json") for a in pilot_assertions(v)]})
    return store_suite(c,settings,uid,{"workspace_id":body.workspace_id,"title":body.title,"model":body.model,
        "language":p["language"],"voices":[body.voice],"sample_rate":16000,"cases":cases,"origin":"pilot_unreviewed_synthetic",
        "pilot_sha256":digest(dumps(p)),"pilot_review_status":p["review_status"]})


def import_csv(c,settings,uid,body):
    # one CSV row per baseline-variant pair; repeated case keys require identical baseline/expectation.
    required={"case_key","kind","expected","baseline","baseline_binding","variant","variant_binding","category","label"}
    reader=csv.DictReader(io.StringIO(body.csv_text))
    if not reader.fieldnames or not required.issubset(reader.fieldnames) or len(set(reader.fieldnames))!=len(reader.fieldnames):
        fail(422,"CSV needs case_key,kind,expected,baseline,baseline_binding,variant,variant_binding,category,label.")
    cases={}
    try:
        for i,r in enumerate(reader):
            if i>=100 or None in r or any(v is None for v in r.values()):
                fail(422,"CSV row limit or malformed row.")
            k=r["case_key"]
            claim={"key":"claim","kind":r["kind"],"value":r["expected"],"unit":r.get("unit") or None}
            b={"text":r["baseline"],"bindings":{"claim":r["baseline_binding"]}}
            v={"text":r["variant"],"bindings":{"claim":r["variant_binding"]},"category":r["category"],"label":r["label"]}
            if k not in cases:
                cases[k]={"key":k,"baseline":b,"expected":[claim],"variants":[],"date_order":r.get("date_order") or None}
            case=cases[k]
            if case["baseline"]!=b or case["expected"]!=[claim] or case["date_order"]!=(r.get("date_order") or None):
                fail(422,"Repeated case rows require identical expected information and baseline.")
            case["variants"].append(v)
        suite=Suite(workspace_id=body.workspace_id,title=body.title,language=body.language,model=body.model,
                    voices=body.voices,sample_rate=body.sample_rate,cases=[Case.model_validate(r) for r in cases.values()])
    except (ValueError,ValidationError,csv.Error):
        fail(422,"Invalid CSV case or condition. Inspect required fields and length limits.")
    return create_suite(c,settings,uid,suite)


def config_pin(settings,model):
    return digest(dumps([configuration_digest(settings,model),configuration_digest(settings,"saaras:v4")]))


def corrected_suite(c,settings,user,rid,body):
    uid=user["id"]; r=owned_run(c,uid,rid)
    if r["status"] not in ("completed","partial"):
        fail(422,"Corrected retest requires a finished source run.")
    m=checked(r["manifest"],r["checksum"])
    pair=[t for t in m["trials"] if t["pair_key"]==body.pair_key]
    if not pair or not any(t["side"]=="variant" for t in pair):
        fail(404,"Selected pair not found.")
    source=owned_suite(c,uid,r["suite_id"]); data=checked(source["payload"],source["checksum"])
    if data["origin"]=="pilot_unreviewed_synthetic":
        fail(422,"For a custom correction of pilot wording, create an explicit typed-claim suite; original pilot evidence stays intact.")
    variant=body.corrected.model_dump(mode="json")
    first=pair[0]
    old=next(t for t in pair if t["side"]=="variant")
    if variant["text"]==old["condition"]["text"] and variant["expression"]==old["condition"]["expression"]:
        fail(422,"A correction must change the tested condition.")
    case=next(x for x in data["cases"] if x["key"]==first["case_key"])
    try:
        valid=Case.model_validate({"key":case["key"],"baseline":case["baseline"],"expected":case["expected"],
                              "variants":[variant],"date_order":case["date_order"]}).model_dump(mode="json")
    except ValidationError:
        fail(422,"Correction must preserve the claim bindings and change one controlled factor relative to the baseline.")
    result={**data,"title":body.title,"voices":[first["voice"]],"cases":[valid],"origin":"corrected_retest",
            "retest_of":{"run_id":rid,"manifest_checksum":r["checksum"],"pair_key":body.pair_key,"note":body.note}}
    return store_suite(c,settings,uid,result)


def plan_run(c,settings,user,suite_id,body):
    uid=user["id"]
    row=owned_suite(c,uid,suite_id); data=checked(row["payload"],row["checksum"])
    cases={case["key"]:case for case in data["cases"]}
    if body.case_ids and (not set(body.case_ids).issubset(cases) or len(set(body.case_ids))!=len(body.case_ids)):
        fail(422,"Choose distinct existing suite cases.")
    if body.phase=="screening" and (body.repeat_count!=1 or body.prior_run_id or body.pair_keys):
        fail(422,"Screening uses a single trial pair; confirmation is separate.")
    prior_pairs=None
    if body.phase=="confirmation":
        if body.repeat_count!=5 or not body.prior_run_id or not body.pair_keys:
            fail(422,"Confirmation requires selected screened pairs and five fresh repeats.")
        prior=owned_run(c,uid,body.prior_run_id)
        if prior["suite_id"]!=suite_id or prior["phase"]!="screening" or prior["status"] not in ("completed","partial"):
            fail(422,"Choose a finished screening run from the same immutable suite.")
        if not current_protocol(checked(prior["manifest"],prior["checksum"])):
            fail(409,"Prior screening used an earlier recognition plan; create a fresh screening.")
        if prior["config_pin"]!=config_pin(settings,data["model"]):
            fail(409,"Provider configuration changed since screening; create a new screening plan.")
        previous=view(c,uid,prior["id"])
        eligible={p["pair_key"] for p in previous["summary"]["pairs"] if p["eligible_screening"] or p["eligible_listening"]}
        if not set(body.pair_keys).issubset(eligible) or len(set(body.pair_keys))!=len(body.pair_keys):
            fail(422,"Select eligible screened or listened pairs only.")
        prior_pairs=set(body.pair_keys)
    trials=[]
    for key in body.case_ids or cases:
        case=cases[key]
        for voice_idx,voice in enumerate(data["voices"]):
            for variant_idx,v in enumerate(case["variants"]):
                if not v["applicable"]:
                    continue
                pair_key=f"{key}:{voice_idx}:{variant_idx}"
                if prior_pairs is not None and pair_key not in prior_pairs:
                    continue
                for repeat in range(1,body.repeat_count+1):
                    for side,condition in (("baseline",case["baseline"]),("variant",v)):
                        entries=entries_for(settings,data,case,condition,voice)
                        trials.append({"trial_key":f"{pair_key}:{repeat}:{side}","pair_key":pair_key,
                            "case_key":key,"variant_label":v["label"],"category":v["category"],"repeat":repeat,
                            "side":side,"condition":condition,"voice":voice,"entries":entries,
                            "expected":case["expected"],"pilot_assertions":case.get("pilot_assertions"),
                            "date_order":case["date_order"],"asset_id":None})
        if body.phase=="screening":
            for control_idx,control in enumerate(case.get("controls",[])):
                audio=store.owned(c,uid,control["asset_id"],row["workspace"])
                store.verify_version(c,audio)
                trials.append({"trial_key":f"{key}:control:{control_idx}","pair_key":None,"case_key":key,
                    "side":"control","repeat":1,"voice":None,"entries":[],"condition":control["condition"],
                    "expected":case["expected"],"date_order":case["date_order"],
                    "asset_id":audio["id"],"audio_sha":audio["checksum"],"known_verdict":control["known_verdict"],
                    "known_spoken_values":control["known_spoken_values"]})
    if not trials or (prior_pairs is not None and {t["pair_key"] for t in trials}!=prior_pairs):
        fail(422,"No applicable selected trial pairs, or confirmation selection incomplete.")
    supervised = body.supervised or data["model"] == "configured-preview"
    if supervised and (body.concurrency != 1 or body.max_asr_parts_per_trial != 1
                       or any(len(t["entries"]) > 1 for t in trials)):
        fail(422,"Supervised runs require one active trial, one TTS request per recording, and one ASR request per trial.")
    max_calls=sum(len(t["entries"])+body.max_asr_parts_per_trial for t in trials)
    manifest={"protocol":PROTOCOL,"suite_id":suite_id,"suite_checksum":row["checksum"],"workspace_id":row["workspace"],
              "phase":body.phase,"prior_run_id":body.prior_run_id,"repeat_count":body.repeat_count,
              "concurrency":body.concurrency,"max_asr_parts_per_trial":body.max_asr_parts_per_trial,
              "max_requests":max_calls,"tts_requests":sum(len(t["entries"]) for t in trials),
              "asr_requests_upper_bound":len(trials)*body.max_asr_parts_per_trial,
              "model":data["model"],"language":data["language"],"sample_rate":data["sample_rate"],
              "provider_configuration_pin":config_pin(settings,data["model"]),
              "asr_model":ASR_MODEL,"asr_mode":ASR_MODE,"asr_timestamp_granularity":ASR_TIMING,
              "supervised":supervised,
              "trials":trials,"confirmation_rule":"Five fresh pairs; variant >=3 incorrect and baseline <=1 incorrect, all five pairs independently listened and conclusive. Raw counts only."}
    raw=dumps(manifest)
    if max_calls>MAX_REQUESTS or len(raw.encode())>MAX_MANIFEST:
        fail(422,"Select fewer cases, voices or variants; manifest exceeds bounded request or storage limit.")
    if c.execute("SELECT count(*) FROM beta_runs WHERE owner=?",(uid,)).fetchone()[0]>=MAX_RUNS:
        fail(409,"Run history limit reached.")
    rid=ident();ts=now()
    c.execute("INSERT INTO beta_runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (rid,suite_id,uid,row["workspace"],body.phase,body.prior_run_id,raw,digest(raw),"draft",None,ts,config_pin(settings,data["model"])))
    for i,t in enumerate(trials):
        c.execute("INSERT INTO beta_trials(id,run_id,ordinal,trial_key,audio_asset,status,created,updated) VALUES(?,?,?,?,?,?,?,?)",
                 (ident(),rid,i,t["trial_key"],t["asset_id"],"pending",ts,ts))
    return view(c,uid,rid)


def current_protocol(manifest):
    return (
        manifest.get("protocol") == PROTOCOL
        and manifest.get("asr_model") == ASR_MODEL
        and manifest.get("asr_mode") == ASR_MODE
        and manifest.get("asr_timestamp_granularity") == ASR_TIMING
        and isinstance(manifest.get("supervised"), bool)
        and (manifest.get("model")!="configured-preview" or manifest["supervised"])
        and (not manifest["supervised"] or (
            manifest.get("concurrency")==1 and manifest.get("max_asr_parts_per_trial")==1
            and all(len(t["entries"])<=1 for t in manifest.get("trials",[]))
        ))
    )


def approve(c,settings,user,rid,body):
    r=owned_run(c,user["id"],rid); m=checked(r["manifest"],r["checksum"])
    if body.manifest_checksum!=r["checksum"] or body.max_requests!=m["max_requests"]:
        fail(409,"Approval does not match the exact manifest and request ceiling.")
    if not current_protocol(m):
        fail(409,"Recognition plan changed; create and review a new manifest.")
    if r["status"]=="approved":
        return view(c,user["id"],rid)
    if r["status"]!="draft":
        fail(409,"Run can no longer be approved.")
    if not foundation_ready(settings,user):
        fail(503,"Verified live access and free-credit authorization are unavailable.")
    if r["config_pin"]!=m["provider_configuration_pin"] or r["config_pin"]!=config_pin(settings,m["model"]):
        fail(409,"Provider configuration changed; plan again.")
    if reserved_calls(c)+m["max_requests"]>settings.foundation_call_cap:
        fail(429,"The approved maximum exceeds remaining local request slots (not provider credits).")
    c.execute("UPDATE beta_runs SET status='approved',approved_at=? WHERE id=?",(now(),rid))
    return view(c,user["id"],rid)


def trial_update(c,t,**values):
    values["updated"]=now()
    c.execute("UPDATE beta_trials SET "+",".join(k+"=?" for k in values)+" WHERE id=?",(*values.values(),t["id"]))


def trial_rows(c,rid):
    return [dict(t) for t in c.execute("SELECT * FROM beta_trials WHERE run_id=? ORDER BY ordinal",(rid,))]


def trial_jobs(c,t):
    jobs=[]
    if t["generation_id"]:
        jobs.extend(r[0] for r in c.execute("SELECT job FROM studio_generation_segments WHERE generation=?",(t["generation_id"],)))
    if t["transcription_id"]:
        jobs.extend(r[0] for r in c.execute("SELECT job FROM transcription_parts WHERE request=?",(t["transcription_id"],)))
    return jobs


def complete_evidence(c,r,t,plan,transcript_id):
    tr,req=versions.verified_source(c,r["owner"],transcript_id)
    rev=versions.revision(c,tr,1)
    if rev["kind"]!="provider_original" or req["source_asset"]!=t["audio_asset"] or req["id"]!=t["transcription_id"]:
        fail(409,"Transcript must be actual initial provider evidence from this trial.")
    asset=store.owned(c,r["owner"],t["audio_asset"],r["workspace"])
    if plan["side"]=="control" and asset["checksum"]!=plan["audio_sha"]:
        fail(409,"Human control bytes changed.")
    m=checked(r["manifest"],r["checksum"])
    configuration=json.loads(req["configuration"])
    expected=ASRPlan(asset_id=t["audio_asset"],language=m["language"],
                     mode=m["asr_mode"],timestamp_granularity=m["asr_timestamp_granularity"])
    if configuration!=expected.model_dump(mode="json"):
        fail(409,"Provider transcript configuration differs from reviewed manifest.")
    text=rev["text"]
    if plan.get("pilot_assertions"):
        report=pilot_screen(text,[Assertion.model_validate(a) for a in plan["pilot_assertions"]]).model_dump(mode="json")
        status={"automated_pass":"screening_passed","suspected_mismatch":"potential_discrepancy"}.get(report["status"],"uncertain")
        results=report["results"]
    else:
        results=[screen(plan["condition"]["text"],{**claim,"binding":plan["condition"]["bindings"][claim["key"]]},text,plan["date_order"]) for claim in plan["expected"]]
        statuses={x["status"] for x in results}
        status="potential_discrepancy" if "potential_discrepancy" in statuses else "screening_passed" if statuses=={"screening_passed"} else "uncertain"
    # Screening cannot prove synthesis quality or speaker truth.
    evidence={"audio_asset":asset["id"],"audio_sha256":asset["checksum"],"duration_ms":asset["duration_ms"],
              "transcript_id":transcript_id,"transcript_revision":rev,"asr_configuration":json.loads(req["configuration"]),
              "generation_id":t["generation_id"],"transcription_id":req["id"],
              "job_ids":trial_jobs(c,t),"screening":status,"findings":results,
              "limitations":"ASR disagreement is a candidate, not a confirmed speech error."}
    raw=dumps(evidence)
    trial_update(c,t,status="evaluated",transcript_id=transcript_id,evidence=raw,evidence_sha=digest(raw))


class WaitForFresh(Exception):
    def __init__(self, retry):
        self.retry = retry


def fresh(c,before_ids,after_ids):
    if len(after_ids)!=len(set(after_ids)):
        raise WaitForFresh(False)
    overlapping=set(after_ids)&before_ids
    if overlapping:
        states=[c.execute("SELECT status,outcome_unknown FROM shared_jobs WHERE id=?",(jid,)).fetchone() for jid in overlapping]
        raise WaitForFresh(all(x["status"] in ("queued","running","cancellation_requested") and not x["outcome_unknown"] for x in states))


def enqueue_generation(c,settings,user,r,t,p,m):
    title="Beta "+p["case_key"]
    d=draft(title,m["model"],m["language"],p["voice"],m["sample_rate"],p["condition"])
    entries=studio.plan(settings,studio.verify_draft(settings,d))
    if entries!=p["entries"] or (m["supervised"] and len(entries)!=1):
        fail(409,"Planned generation configuration changed.")
    before={x[0] for x in c.execute("SELECT id FROM shared_jobs WHERE owner=?",(user["id"],))}
    sc=studio.save(c,settings,user["id"],Script(workspace_id=r["workspace"],**d))
    sr=studio.owned_script(c,user["id"],sc["id"]); rev=studio.version(c,sr,1)
    g=studio.create_generation(c,settings,user,sr,rev,"beta:"+t["id"],entries)
    fresh(c,before,[part["job"]["id"] for part in g["parts"]])
    trial_update(c,t,generation_id=g["id"],status="generating")


def enqueue_transcription(c,settings,user,r,t,m):
    if not current_protocol(m):
        fail(409,"Recognition plan changed; create a new manifest.")
    body=ASRSubmit(asset_id=t["audio_asset"],language=m["language"],mode=m["asr_mode"],
        timestamp_granularity=m["asr_timestamp_granularity"],idempotency_key="beta-asr:"+t["id"],
        permits_provider_processing=True,confirms_free_credits_and_no_billing=True)
    _asset,bounds,*_=asr.plan(c,settings,user,ASRPlan.model_validate(body.model_dump(exclude={"idempotency_key","permits_provider_processing","confirms_free_credits_and_no_billing"})))
    if len(bounds)>m["max_asr_parts_per_trial"]:
        fail(422,"Recording requires more ASR requests than approved. Audio retained; create a separately reviewed plan.")
    before={x[0] for x in c.execute("SELECT id FROM shared_jobs WHERE owner=?",(user["id"],))}
    a=asr.submit(c,settings,user,body)
    fresh(c,before,[part["job"]["id"] for part in a["parts"]])
    trial_update(c,t,transcription_id=a["id"],status="transcribing")


def supervised_step(c,r,m,rows):
    """A checksum-bound single dispatch; reject stale/replayed step approvals."""
    if r["status"]!="approved" or not current_protocol(m) or not m.get("supervised"):
        return None
    # Never allow another step while any provider job is active, including a
    # different workspace. Historical uncertain results are not replayed.
    if c.execute("SELECT 1 FROM shared_jobs WHERE status IN ('queued','running','cancellation_requested') LIMIT 1").fetchone():
        return None
    if any(t["status"] in ("failed","cancelled") for t in rows):
        return None
    for t in rows:
        if t["status"]=="evaluated":
            continue
        p=m["trials"][t["ordinal"]]
        if t["status"]=="pending":
            operation="speech_recognition" if p["side"]=="control" else "speech_generation"
        elif t["status"]=="generating" and t["audio_asset"] and not t["transcription_id"]:
            operation="speech_recognition"
        else:
            return None  # Await actual materialization or review of failure.
        if operation=="speech_recognition":
            asset=store.owned(c,r["owner"],t["audio_asset"],r["workspace"])
            data_input={"asset_id":asset["id"],"sha256":asset["checksum"],
                        "analysis_sha256":asset["analysis_checksum"]}
        else:
            data_input={"sha256":digest(dumps(p["entries"]))}
        data={"run_id":r["id"],"manifest_checksum":r["checksum"],
              "trial_id":t["id"],"operation":operation,"requests":1,"input":data_input}
        return {**data,"step_checksum":digest(dumps(data))}
    return None


def stop_stale_run(c,r,rows):
    for t in rows:
        if t["status"] not in ("pending",*ACTIVE):
            continue
        for jid in trial_jobs(c,t):
            j=c.execute("SELECT status FROM shared_jobs WHERE id=?",(jid,)).fetchone()
            if j and j["status"] in ("queued","running","cancellation_requested"):
                cancel(c,r["owner"],jid)
        trial_update(c,t,status="cancelled",error="Earlier recognition plan; create a new manifest. Retained evidence is unchanged.")
    c.execute("UPDATE beta_runs SET status='partial' WHERE id=?",(r["id"],))


def advance(c,settings,user,rid,*,return_changed=False,step=None):
    uid=user["id"]; r=owned_run(c,uid,rid);m=checked(r["manifest"],r["checksum"])
    def output(changed):
        return changed if return_changed else view(c,uid,rid)
    if r["status"]!="approved":
        if step is not None:
            fail(409,"Run is not approved for additional steps.")
        return output(False)
    # Refresh actual job statuses first, even after a local access gate changes.
    rows=trial_rows(c,rid)
    if not current_protocol(m):
        stop_stale_run(c,r,rows)
        return output(True)
    for t in rows:
        p=m["trials"][t["ordinal"]]
        if p["trial_key"]!=t["trial_key"]:
            fail(409,"Trial manifest integrity mismatch.")
        if t["status"]=="generating" and t["generation_id"]:
            g=studio.generation_view(c,studio.owned_generation(c,uid,t["generation_id"]))
            if g["status"] in ("failed","partial_failure"):
                trial_update(c,t,status="failed",error="Generation failed or partial; inspect generation jobs.")
                return output(True)
            if g["status"]=="completed" and not t["audio_asset"]:
                trial_update(c,t,audio_asset=g["assembled_asset"])
                return output(True)
        if t["status"]=="transcribing" and t["transcription_id"]:
            a=asr.request_view(c,asr.request_row(c,uid,t["transcription_id"]))
            if a["status"] in ("failed","partial_failure"):
                trial_update(c,t,status="failed",error="Transcription failed or partial; inspect transcription jobs.")
                return output(True)
            if a["status"]=="completed":
                try:
                    complete_evidence(c,r,t,p,a["transcript_id"])
                except HTTPException as e:
                    trial_update(c,t,status="failed",error=str(e.detail)[:300])
                return output(True)
    if not any(t["status"] in ("pending",*ACTIVE) for t in rows):
        c.execute("UPDATE beta_runs SET status=? WHERE id=?",("completed" if all(t["status"]=="evaluated" for t in rows) else "partial",rid))
        return output(True)
    if m["supervised"] and any(t["status"]=="failed" for t in rows):
        # An unsuccessful or uncertain earlier call is retained. Never proceed
        # automatically to a new trial, or interpret failed ASR as a TTS error.
        for t in rows:
            if t["status"]=="pending":
                trial_update(c,t,status="cancelled",error="Supervised run stopped after an unsuccessful step.")
        c.execute("UPDATE beta_runs SET status='partial' WHERE id=?",(rid,))
        return output(True)
    if m["supervised"] and step is None:
        return output(False)
    approved_step=supervised_step(c,r,m,rows) if m["supervised"] else None
    if step is not None and (
        not approved_step or step.manifest_checksum!=r["checksum"]
        or step.step_checksum!=approved_step["step_checksum"]
    ):
        fail(409,"Step is not current. Refresh the exact plan and reconcile previous usage.")
    # Never spend a credit under changed configuration, even for previously approved manifests.
    if not foundation_ready(settings,user) or r["config_pin"]!=m["provider_configuration_pin"] or r["config_pin"]!=config_pin(settings,m["model"]):
        if step is not None:
            fail(409,"Provider configuration or authorization changed; no new request was queued.")
        return output(False)
    if step is not None and reserved_calls(c)+1>settings.foundation_call_cap:
        fail(429,"No remaining local request slots.")
    active=sum(t["status"] in ACTIVE for t in rows)
    for t in rows:
        pending=t["status"]=="pending"
        asr_ready=(t["status"]=="generating" and t["audio_asset"] and not t["transcription_id"])
        if not asr_ready and not (pending and active<m["concurrency"]):
            continue
        if approved_step and t["id"]!=approved_step["trial_id"]:
            continue
        p=m["trials"][t["ordinal"]]
        c.execute("SAVEPOINT beta_step")
        try:
            if asr_ready or p["side"]=="control":
                enqueue_transcription(c,settings,user,r,t,m)
            else:
                enqueue_generation(c,settings,user,r,t,p,m)
        except WaitForFresh as e:
            c.execute("ROLLBACK TO beta_step");c.execute("RELEASE beta_step")
            # Existing identical active/unknown jobs may not count as a fresh trial.
            if e.retry:
                continue
            trial_update(c,t,status="failed",error="Identical active or unresolved request prevented a provably fresh dispatch.")
            return output(True)
        except HTTPException as e:
            c.execute("ROLLBACK TO beta_step");c.execute("RELEASE beta_step")
            if e.status_code==429 and reserved_calls(c)<settings.foundation_call_cap:
                return output(False)  # rate/active cap; wait for durable worker
            trial_update(c,t,status="failed",error=str(e.detail)[:300])
            return output(True)
        else:
            c.execute("RELEASE beta_step")
            return output(True)
    return output(False)


def advance_one(db,settings):
    with db.connect(write=True) as c:
        # All provider processing continues through shared worker; at most one
        # transition per tick and no blind replays after restart.
        active=c.execute("SELECT r.id,r.owner FROM beta_runs r WHERE r.status='approved' ORDER BY r.created,r.id LIMIT 100").fetchall()
        for r in active:
            u=c.execute("SELECT * FROM users WHERE id=?",(r["owner"],)).fetchone()
            if not u:
                continue
            c.execute("SAVEPOINT beta_worker")
            try:
                changed=advance(c,settings,dict(u),r["id"],return_changed=True)
            except (HTTPException, ValueError, KeyError, IndexError, TypeError):
                c.execute("ROLLBACK TO beta_worker");c.execute("RELEASE beta_worker")
                # Invalid stored evidence must not starve unrelated provider jobs.
                # Stop orchestration; known queued jobs are handled by existing job fences.
                c.execute("UPDATE beta_runs SET status='partial' WHERE id=?",(r["id"],))
                c.execute("UPDATE beta_trials SET status='failed',error='Stored beta provenance invalid; orchestration stopped.',updated=? WHERE run_id=? AND status IN ('pending','generating','transcribing')",(now(),r["id"]))
                return True
            else:
                c.execute("RELEASE beta_worker")
                if changed:
                    return True
    return False


def cancel_run(c,user,rid):
    r=owned_run(c,user["id"],rid)
    if r["status"] in ("completed","partial","cancelled"):
        return view(c,user["id"],rid)
    for t in trial_rows(c,rid):
        if t["status"] in ("pending",*ACTIVE):
            for jid in set(trial_jobs(c,t)):
                cancel(c,user["id"],jid)
            trial_update(c,t,status="cancelled",error="Run cancelled; already dispatched requests may still incur usage.")
    c.execute("UPDATE beta_runs SET status='cancelled' WHERE id=?",(rid,))
    return view(c,user["id"],rid)


def review(c,user,rid,tid,body):
    owned_run(c,user["id"],rid)
    t=c.execute("SELECT * FROM beta_trials WHERE id=? AND run_id=?",(tid,rid)).fetchone()
    if not t or t["status"]!="evaluated":
        fail(404,"Completed trial not found.")
    if body.evidence_sha!=t["evidence_sha"]:
        fail(409,"Evidence revision changed.")
    e=checked(t["evidence"],t["evidence_sha"])
    row=store.owned(c,user["id"],e["audio_asset"]);store.verify_version(c,row)
    if row["checksum"]!=e["audio_sha256"]:
        fail(409,"Evidence audio changed.")
    c.execute("INSERT INTO beta_reviews VALUES(?,?,?,?,?,?,?,?)",(ident(),tid,user["id"],body.evidence_sha,body.verdict,
              body.note,int(body.independently_listened),now()))
    return view(c,user["id"],rid)


def summary(trials,phase):
    grouped={}; controls=[]
    for t in trials:
        if t["side"]=="control":
            state=t["evidence"]["screening"] if t["evidence"] else None
            controls.append({"trial_id":t["id"],"known_verdict":t["known_verdict"],
                "screening":state,
                "checker_disagreement":((t["known_verdict"]=="correct") != (state=="screening_passed"))
                    if state in ("screening_passed","potential_discrepancy") else None,
                "known_truth_source":"user-attested independent truth; not verified by ASR"})
            continue
        grouped.setdefault(t["pair_key"],{}).setdefault(t["repeat"],{})[t["side"]]=t
    pairs=[]
    for key,repeats in grouped.items():
        outcomes=[]
        for number,sides in sorted(repeats.items()):
            vals=[]
            for side in ("baseline","variant"):
                t=sides[side];e=t["evidence"]
                screen_state=e["screening"] if e else None
                verdict=t["reviews"][0] if t["reviews"] else None
                human=verdict["verdict"] if verdict and verdict["independently_listened"] and verdict["verdict"]!="uncertain" else None
                vals.append({"screening":screen_state,"listening":human})
            outcomes.append({"repeat":number,"baseline":vals[0],"variant":vals[1]})
        sx=[o for o in outcomes if all(o[k]["screening"] in ("screening_passed","potential_discrepancy") for k in ("baseline","variant"))]
        hx=[o for o in outcomes if all(o[k]["listening"] in ("correct","incorrect") for k in ("baseline","variant"))]
        b=sum(o["baseline"]["listening"]=="incorrect" for o in hx);v=sum(o["variant"]["listening"]=="incorrect" for o in hx)
        pairs.append({"pair_key":key,"outcomes":outcomes,"eligible_screening":len(sx),"eligible_listening":len(hx),
                      "screening_worse":sum(o["baseline"]["screening"]=="screening_passed" and o["variant"]["screening"]=="potential_discrepancy" for o in sx),
                      "screening_better":sum(o["baseline"]["screening"]=="potential_discrepancy" and o["variant"]["screening"]=="screening_passed" for o in sx),
                      "human_worse":sum(o["baseline"]["listening"]=="correct" and o["variant"]["listening"]=="incorrect" for o in hx),
                      "human_better":sum(o["baseline"]["listening"]=="incorrect" and o["variant"]["listening"]=="correct" for o in hx),
                      "baseline_incorrect":b,"variant_incorrect":v,
                      "confirmation":("rule_met" if v>=3 and b<=1 else "rule_not_met") if phase=="confirmation" and len(hx)==5 else "not_evaluable"})
    totals={k:sum(p[k] for p in pairs) for k in ("eligible_screening","eligible_listening","screening_worse","screening_better","human_worse","human_better")}
    return {"pairs":pairs,"control_disagreements":controls,"totals":totals,
            "scope":"Raw eligible paired counts, not statistical significance. Screening is not ground truth; listener independence is user-attested."}


def view(c,uid,rid):
    r=owned_run(c,uid,rid);m=checked(r["manifest"],r["checksum"]);trials=[]
    for t in trial_rows(c,rid):
        p=m["trials"][t["ordinal"]]
        if p["trial_key"]!=t["trial_key"]:
            fail(409,"Trial manifest integrity mismatch.")
        evidence=checked(t["evidence"],t["evidence_sha"]) if t["evidence"] else None
        reviews=[dict(z) for z in c.execute("SELECT id,evidence_sha,verdict,note,independently_listened,created FROM beta_reviews WHERE trial_id=? AND evidence_sha=? ORDER BY rowid DESC",(t["id"],t["evidence_sha"]))]
        receipts=[dict(z) for j in trial_jobs(c,t) for z in c.execute("SELECT id,status,model_alias,error_code,receipt,attempts FROM shared_jobs WHERE id=? AND owner=?",(j,uid))]
        generation_parts=[]
        if t["generation_id"]:
            g=studio.generation_view(c,studio.owned_generation(c,uid,t["generation_id"]))
            for part in g["parts"]:
                a=store.owned(c,uid,part["audio_asset"],r["workspace"]) if part["audio_asset"] else None
                generation_parts.append({"ordinal":part["ordinal"],"position":part["position"],"part":part["part"],
                    "audio_asset":a["id"] if a else None,"audio_sha256":a["checksum"] if a else None,
                    "job_id":part["job"]["id"],"status":part["job"]["status"],"storage_error":part["storage_error"]})
        trials.append({**p,**{k:v for k,v in t.items() if k not in ("evidence","run_id")},
                       "evidence":evidence,"reviews":reviews,"job_receipts":receipts,"generation_parts":generation_parts})
    from .acoustic import list_for_run
    return {"id":rid,"suite_id":r["suite_id"],"workspace_id":r["workspace"],"phase":r["phase"],"status":r["status"],
            "manifest_checksum":r["checksum"],"manifest":m,"max_requests":m["max_requests"],"approved_at":r["approved_at"],
            "created":r["created"],"trials":trials,"summary":summary(trials,r["phase"]),
            "acoustic_reports":list_for_run(c,uid,rid),
            "next_supervised_step":supervised_step(c,r,m,trial_rows(c,rid))}
