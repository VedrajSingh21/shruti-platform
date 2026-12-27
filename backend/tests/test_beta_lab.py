"""Only isolated HTTP/PCM fixtures; never sends a real provider request."""
import base64
import io
import json
import tempfile
import unittest
import wave
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from shruti_backend.beta_lab import service as beta
from shruti_backend.config import Settings
from shruti_backend.db import Database, digest, dumps
from shruti_backend.foundation import jobs
from shruti_backend.foundation.providers import SarvamAdapter
from shruti_backend.main import create_app
from shruti_backend.studio.materialize import reconcile_one
from shruti_backend.transcription.materialize import reconcile_one as reconcile_asr


def wav(n):
    f=io.BytesIO()
    with wave.open(f,"wb") as w:
        w.setparams((1,2,16000,0,"NONE","not compressed"))
        w.writeframes(int(n).to_bytes(2,"little",signed=True)*16000)
    return f.getvalue()


class BetaLabTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.settings=replace(Settings.load(),database=Path(temp.name)/"beta.sqlite3",
            origin="http://localhost:3000",local_auth=True,email_auth=False,
            live_enabled=True,live_owner="local:beta@example.invalid",foundation_enabled=True,
            foundation_free_credits=True,foundation_call_cap=60,provider_key="fixture-only-beta-key")
        for name in ("start","close"):
            p=patch("shruti_backend.main.SharedWorker."+name)
            p.start();self.addCleanup(p.stop)
        self.a=self.client("beta");self.b=self.client("other")
        self.db=self.a.app.state.db
        self.wid=self.post("/workspaces",{"name":"Beta fixture workspace"}).json()["id"]
        self.calls=[]; self.asr_count=0

    @property
    def headers(self):
        return {"Origin":self.settings.origin,"X-Shruti-Request":"1"}

    def client(self,name):
        app=create_app(self.settings)
        if not any(getattr(r,"path",None)=="/api/v1/beta-lab/suites" for r in app.routes):
            from shruti_backend.beta_lab.api import router
            app.include_router(router)
        c=TestClient(app,base_url=self.settings.origin);c.__enter__();self.addCleanup(c.__exit__,None,None,None)
        r=c.post("/api/v1/auth/register",headers=self.headers,json={"email":name+"@example.invalid","name":name,"password":"fixture-only-password","accepted":True})
        self.assertEqual(r.status_code,200,r.text);return c

    def post(self,path,body,client=None):
        return (client or self.a).post("/api/v1"+path,headers=self.headers,json=body)

    def get(self,path,client=None):
        return (client or self.a).get("/api/v1"+path)

    def checked(self,r,status=200):
        self.assertEqual(r.status_code,status,r.text);return r.json()

    def suite_body(self):
        return {"workspace_id":self.wid,"title":"Fixture suite","model":"bulbul:v3",
                "language":"en-IN","voices":["shubh"],"cases":[{"key":"amount","expected":[
                    {"key":"amount","kind":"number","value":"10"}],
                    "baseline":{"text":"The count is 10 today.","bindings":{"amount":"10"}},
                    "variants":[{"text":"The count is ten today.","bindings":{"amount":"ten"},"label":"Number representation","category":"number_format"}]}]}

    def suite(self):
        return self.checked(self.post("/beta-lab/suites",self.suite_body()),201)

    def plan(self,sid,**body):
        return self.checked(self.post("/beta-lab/suites/"+sid+"/plan",body),201)

    def approval(self,plan):
        return {"manifest_checksum":plan["manifest_checksum"],"max_requests":plan["max_requests"],"confirms_same_meaning":True,
                "confirms_independent_fluent_text_review":True,"permits_provider_processing":True,"confirms_free_credits_and_no_billing":True}

    def complete(self,run,db=None):
        db=db or self.db
        def handler(req):
            self.assertEqual(req.url.host,"api.sarvam.ai")
            self.calls.append(req.url.path)
            if req.url.path=="/text-to-speech":
                return httpx.Response(200,json={"audios":[base64.b64encode(wav(len(self.calls))).decode()],"request_id":"fixture-generation"})
            if req.url.path=="/speech-to-text":
                self.assertIn(b'name="timestamp_granularity"',req.content)
                self.assertIn(b"\r\n\r\nword\r\n",req.content)
                self.asr_count+=1
                text="The count is 10 today." if self.asr_count%2 else "The count is 12 today."
                return httpx.Response(200,json={"transcript":text,"language_code":"en-IN"})
            self.fail("Unexpected provider path "+req.url.path)
        for _ in range(300):
            if reconcile_one(db,self.settings) or reconcile_asr(db,self.settings):
                continue
            if beta.advance_one(db,self.settings):
                continue
            if jobs.process_one(db,self.settings,lambda x:SarvamAdapter(x,httpx.MockTransport(handler),sleep=lambda _:None)):
                continue
            state=self.checked(self.get("/beta-lab/runs/"+run["id"]))
            self.assertIn(state["status"],("completed","partial","cancelled"),state)
            return state
        self.fail("Worker did not converge")

    def test_paired_screening_review_and_exact_export(self):
        suite=self.suite();p=self.plan(suite["id"],concurrency=1)
        path="/beta-lab/runs/"+p["id"]
        self.assertEqual(p["max_requests"],4)
        self.assertEqual(self.get(path,self.b).status_code,404)
        self.assertEqual(self.post(path+"/approve",self.approval(p),self.b).status_code,404)
        over=self.approval(p);over["max_requests"]=5
        self.assertEqual(self.post(path+"/approve",over).status_code,409)
        self.checked(self.post(path+"/approve",self.approval(p)))
        self.checked(self.post(path+"/approve",self.approval(p)))
        self.assertEqual(self.calls,[])
        r=self.complete(p,Database(self.settings.database))
        self.assertEqual(r["status"],"completed")
        self.assertEqual(len(self.calls),4)
        self.assertEqual(r["summary"]["totals"]["screening_worse"],1,r["summary"])
        self.assertEqual(r["summary"]["totals"]["human_worse"],0)
        pair=r["summary"]["pairs"][0]["pair_key"]
        acoustic_path=path+"/acoustic"
        self.assertEqual(self.post(acoustic_path,{"pair_key":pair,"repeat":1},self.b).status_code,404)
        acoustics=self.checked(self.post(acoustic_path,{"pair_key":pair,"repeat":1}),201)
        self.assertEqual(acoustics["status"],"measured")
        self.assertEqual({v["trial_id"] for v in acoustics["source_trials"].values()},{x["id"] for x in r["trials"]})
        self.assertEqual(acoustics["source_trials"]["baseline"]["transcript_id"],r["trials"][0]["transcript_id"])
        self.assertEqual(len(self.calls),4)
        self.assertEqual(self.checked(self.post(acoustic_path,{"pair_key":pair,"repeat":1}),201)["id"],acoustics["id"])
        self.assertEqual(self.checked(self.get(path))["acoustic_reports"][0]["comparison_id"],acoustics["comparison_id"])

        self.assertTrue(all(t["evidence"] and t["audio_asset"] for t in r["trials"]))
        for t in r["trials"]:
            bad={"evidence_sha":"0"*64,"verdict":"correct","note":"Fixture listening test","listened_to_actual_audio":True,"independently_listened":True}
            self.assertEqual(self.post(path+"/trials/"+t["id"]+"/review",bad).status_code,409)
            good={**bad,"evidence_sha":t["evidence_sha"],"verdict":"correct" if t["side"]=="baseline" else "incorrect"}
            r=self.checked(self.post(path+"/trials/"+t["id"]+"/review",good))
        self.assertEqual(r["summary"]["totals"]["human_worse"],1)
        exported=self.get(path+"/export");self.assertEqual(exported.status_code,200,exported.text[:100] if exported.status_code!=200 else "")
        with zipfile.ZipFile(io.BytesIO(exported.content)) as z:
            report=json.loads(z.read("report.json"))
            self.assertGreaterEqual(len(report["audio_files"]),2)
            for a in report["audio_files"].values():
                self.assertTrue(z.read(a["path"]).startswith(b"RIFF"))
            self.assertEqual(len([n for n in z.namelist() if n.startswith("transcripts/")]),2)
        self.assertEqual(self.get(path+"/export",self.b).status_code,404)
        pair=r["summary"]["pairs"][0]["pair_key"]
        confirmation=self.plan(suite["id"],phase="confirmation",repeat_count=5,prior_run_id=p["id"],pair_keys=[pair],concurrency=2)
        self.assertEqual(confirmation["max_requests"],20)
        self.assertEqual(confirmation["summary"]["pairs"][0]["confirmation"],"not_evaluable")
        self.checked(self.post("/beta-lab/runs/"+confirmation["id"]+"/approve",self.approval(confirmation)))
        r2=self.complete(confirmation)
        self.assertEqual(r2["status"],"completed")
        self.assertEqual(len(self.calls),24)
        ids=[j for t in r2["trials"] for j in t["evidence"]["job_ids"]]
        self.assertEqual(len(ids),len(set(ids)))
        for t in r2["trials"]:
            r2=self.checked(self.post("/beta-lab/runs/"+confirmation["id"]+"/trials/"+t["id"]+"/review",{
                "evidence_sha":t["evidence_sha"],"verdict":"correct" if t["side"]=="baseline" else "incorrect",
                "note":"Fixture review only","listened_to_actual_audio":True,"independently_listened":True}))
        self.assertEqual(r2["summary"]["pairs"][0]["confirmation"],"rule_met")
        correction=self.checked(self.post(path+"/correction",{"pair_key":pair,"title":"Correction fixture",
            "corrected":{"label":"Corrected","category":"context","text":"Today the count is 10.","bindings":{"amount":"10"}},
            "note":"Isolated text revision", "confirms_same_meaning":True}),201)
        self.assertEqual(correction["retest_of"]["manifest_checksum"],p["manifest_checksum"])
        self.assertEqual(correction["cases"][0]["expected"],suite["cases"][0]["expected"])
        self.assertEqual(correction["id"]==suite["id"],False)
        self.assertEqual(self.checked(self.get("/beta-lab/suites/"+suite["id"]))["checksum"],suite["checksum"])
        self.assertEqual(self.plan(correction["id"])["status"],"draft")
        self.assertEqual(len(self.calls),24)

    def test_validation_pilot_import_budget_cancel_and_controls(self):
        body=self.suite_body();body["cases"][0]["variants"][0]["expression"]={"pace":1.5}
        self.assertEqual(self.post("/beta-lab/suites",body).status_code,422)
        p=self.checked(self.post("/beta-lab/suites/pilot",{"workspace_id":self.wid,"model":"bulbul:v3","voice":"shubh","case_ids":["P01"]}),201)
        self.assertEqual(p["origin"],"pilot_unreviewed_synthetic")
        self.assertEqual(self.post("/beta-lab/suites/pilot",{"workspace_id":self.wid,"model":"bulbul:v3","voice":"shubh","case_ids":["P06"]}).status_code,422)
        csv="case_key,kind,expected,baseline,baseline_binding,variant,variant_binding,category,label\nfixture,number,10,Count is 10,10,Count is ten,ten,number_format,Decimal words\n"
        s=self.checked(self.post("/beta-lab/suites/csv",{"workspace_id":self.wid,"title":"CSV fixture","model":"bulbul:v3","language":"en-IN","voices":["shubh"],"csv_text":csv}),201)
        too_big=self.post("/beta-lab/suites/"+s["id"]+"/plan",{"max_asr_parts_per_trial":40})
        self.assertEqual(too_big.status_code,201)
        self.assertEqual(self.post("/beta-lab/runs/"+too_big.json()["id"]+"/approve",self.approval(too_big.json())).status_code,429)
        plan=self.plan(s["id"])
        path="/beta-lab/runs/"+plan["id"]
        self.checked(self.post(path+"/approve",self.approval(plan)))
        self.checked(self.post(path+"/advance",{}))
        cancelled=self.checked(self.post(path+"/cancel",{}))
        self.assertEqual(cancelled["status"],"cancelled")
        self.assertFalse(beta.advance_one(self.db,self.settings))
        self.assertEqual(self.calls,[])
        audio=self.a.post("/api/v1/audio/upload",headers=self.headers,
            data={"workspace_id":self.wid,"rights_confirmed":"true","declared_source":"human_reference"},
            files={"file":("fixture.wav",wav(9),"audio/wav")})
        self.assertEqual(audio.status_code,201,audio.text)
        aid=audio.json()["items"][0]["id"]
        body=self.suite_body();body["cases"][0]["controls"]=[{"asset_id":aid,"condition":body["cases"][0]["baseline"],"known_verdict":"incorrect","known_spoken_values":"Fixture expectation","attests_independent_known_truth":True}]
        s2=self.checked(self.post("/beta-lab/suites",body),201);p2=self.plan(s2["id"])
        self.assertEqual(p2["max_requests"],5)
        self.checked(self.post("/beta-lab/runs/"+p2["id"]+"/approve",self.approval(p2)))
        r=self.complete(p2)
        self.assertEqual(len(r["summary"]["control_disagreements"]),1)
        self.assertEqual(r["summary"]["control_disagreements"][0]["known_verdict"],"incorrect")
        self.assertEqual(r["summary"]["totals"]["eligible_screening"],1)


    def test_configuration_pin_and_corrupt_run_does_not_block_worker(self):
        p=self.plan(self.suite()["id"])
        path="/beta-lab/runs/"+p["id"]
        self.checked(self.post(path+"/approve",self.approval(p)))
        changed=replace(self.settings,provider_key="changed-fixture-key")
        self.assertFalse(beta.advance_one(self.db,changed))
        with self.db.connect(write=True) as c:
            c.execute("UPDATE beta_runs SET manifest=? WHERE id=?",("{}",p["id"]))
        self.assertTrue(beta.advance_one(self.db,self.settings))
        self.assertFalse(beta.advance_one(self.db,self.settings))
        with self.db.connect() as c:
            self.assertEqual(c.execute("SELECT status FROM beta_runs WHERE id=?",(p["id"],)).fetchone()[0],"partial")
        self.assertEqual(self.calls,[])


    def test_supervised_exact_word_pair_with_restart_and_no_unapproved_dispatch(self):
        suite=self.suite()
        p=self.plan(suite["id"],supervised=True)
        path="/beta-lab/runs/"+p["id"]
        self.assertEqual(p["manifest"]["asr_timestamp_granularity"],"word")
        self.assertEqual(p["max_requests"],4)
        self.assertEqual(self.post("/beta-lab/suites/"+suite["id"]+"/plan",{"supervised":True,"concurrency":2}).status_code,422)
        self.checked(self.post(path+"/approve",self.approval(p)))
        self.assertFalse(beta.advance_one(self.db,self.settings))
        self.assertIsNotNone(self.checked(self.get(path))["next_supervised_step"])
        with self.db.connect() as c:
            self.assertEqual(jobs.reserved_calls(c),0)
        self.checked(self.post(path+"/advance",{}))
        with self.db.connect() as c:
            self.assertEqual(jobs.reserved_calls(c),0)

        def handler(req):
            self.calls.append(req.url.path)
            if req.url.path=="/text-to-speech":
                return httpx.Response(200,json={"audios":[base64.b64encode(wav(len(self.calls))).decode()]})
            self.assertEqual(req.url.path,"/speech-to-text")
            self.assertIn(b'name="timestamp_granularity"',req.content)
            self.assertIn(b"\r\n\r\nword\r\n",req.content)
            return httpx.Response(200,json={"transcript":"The count is 10 today.","language_code":"en-IN"})

        for ordinal,operation in enumerate(("speech_generation","speech_recognition",
                                             "speech_generation","speech_recognition"),1):
            db=Database(self.settings.database)
            state=self.checked(self.get(path))
            step=state["next_supervised_step"]
            self.assertEqual(step["operation"],operation)
            self.assertEqual(step["requests"],1)
            self.assertEqual(len(step["input"]["sha256"]),64)
            if operation=="speech_recognition":
                self.assertEqual(step["input"]["asset_id"],next(t["audio_asset"] for t in state["trials"] if t["id"]==step["trial_id"]))
                self.assertEqual(len(step["input"]["analysis_sha256"]),64)
            approval={"manifest_checksum":state["manifest_checksum"],"step_checksum":step["step_checksum"],
                      "confirms_prior_usage_reconciled":True,"confirms_free_credits_and_no_billing":True,
                      "permits_provider_processing":True}
            self.assertEqual(self.post(path+"/step",approval,self.b).status_code,404)
            self.assertEqual(self.post(path+"/step",{**approval,"step_checksum":"0"*64}).status_code,409)
            self.assertEqual(self.post(path+"/step",{**approval,"confirms_prior_usage_reconciled":False}).status_code,422)
            out=self.checked(self.post(path+"/step",approval))
            self.assertIsNone(out["next_supervised_step"])
            self.assertEqual(self.post(path+"/step",approval).status_code,409)
            with db.connect() as c:
                self.assertEqual(jobs.reserved_calls(c),ordinal)
            self.assertTrue(jobs.process_one(db,self.settings,lambda x:SarvamAdapter(x,httpx.MockTransport(handler),sleep=lambda _:None)))
            # Only local materialization is automatic; no next request from a
            # worker tick or the earlier step token (including on restart).
            for _ in range(20):
                if reconcile_one(db,self.settings) or reconcile_asr(db,self.settings) or beta.advance_one(db,self.settings):
                    continue
                break
            self.assertFalse(beta.advance_one(db,self.settings))
            self.assertFalse(jobs.process_one(db,self.settings,lambda x:SarvamAdapter(x,httpx.MockTransport(handler),sleep=lambda _:None)))
            self.assertEqual(len(self.calls),ordinal)
            self.assertEqual(self.post(path+"/step",approval).status_code,409)
            with db.connect() as c:
                self.assertEqual(jobs.reserved_calls(c),ordinal)
        result=self.checked(self.get(path))
        self.assertEqual(result["status"],"completed")
        self.assertEqual(self.calls,["/text-to-speech","/speech-to-text","/text-to-speech","/speech-to-text"])
        self.assertTrue(all(t["evidence"]["asr_configuration"]["timestamp_granularity"]=="word" for t in result["trials"]))

    def test_stale_segment_plan_cannot_be_approved_or_dispatch_queued_job(self):
        suite=self.suite()
        draft=self.plan(suite["id"],supervised=True)
        def stale(run):
            old=dict(run["manifest"])
            old["protocol"]="shruti-paired-beta-v1"
            old["asr_timestamp_granularity"]="segment"
            body=dumps(old);checksum=digest(body)
            with self.db.connect(write=True) as c:
                c.execute("UPDATE beta_runs SET manifest=?,checksum=? WHERE id=?",(body,checksum,run["id"]))
            return {**run,"manifest_checksum":checksum}
        draft=stale(draft)
        self.assertEqual(self.post("/beta-lab/runs/"+draft["id"]+"/approve",self.approval(draft)).status_code,409)
        run=self.plan(suite["id"])
        path="/beta-lab/runs/"+run["id"]
        self.checked(self.post(path+"/approve",self.approval(run)))
        self.assertTrue(beta.advance_one(self.db,self.settings))
        stale(run)
        self.assertTrue(beta.advance_one(self.db,self.settings))
        self.assertEqual(self.checked(self.get(path))["status"],"partial")
        with self.db.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM shared_jobs WHERE status='queued'").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT count(*) FROM shared_jobs WHERE status='cancelled'").fetchone()[0],1)

    def test_supervised_provider_failure_stops_remaining_steps(self):
        p=self.plan(self.suite()["id"],supervised=True)
        path="/beta-lab/runs/"+p["id"]
        r=self.checked(self.post(path+"/approve",self.approval(p)))
        step=r["next_supervised_step"]
        self.checked(self.post(path+"/step",{"manifest_checksum":p["manifest_checksum"],"step_checksum":step["step_checksum"],
                    "confirms_prior_usage_reconciled":True,"confirms_free_credits_and_no_billing":True,"permits_provider_processing":True}))
        def fail_transport(req):
            self.calls.append(req.url.path)
            return httpx.Response(200,json={"audios":[]})
        self.assertTrue(jobs.process_one(self.db,self.settings,lambda x:SarvamAdapter(x,httpx.MockTransport(fail_transport),sleep=lambda _:None)))
        for _ in range(20):
            if reconcile_one(self.db,self.settings) or beta.advance_one(self.db,self.settings):
                continue
            break
        state=self.checked(self.get(path))
        self.assertEqual(state["status"],"partial")
        self.assertIsNone(state["next_supervised_step"])
        self.assertEqual(self.calls,["/text-to-speech"])
        self.assertFalse(beta.advance_one(self.db,self.settings))
        with self.db.connect() as c:
            self.assertEqual(c.execute("SELECT outcome_unknown FROM shared_jobs").fetchone()[0],1)
