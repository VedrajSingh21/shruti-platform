"""Private Atlas integration with actual shared library bytes (isolated test fixture)."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from shruti_backend.config import Settings
from shruti_backend.main import create_app
from test_platform import tone


class SpeechAtlasTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.settings=replace(Settings.load(),database=Path(temp.name)/"atlas.sqlite3",origin="http://localhost:3000",local_auth=True,email_auth=False,live_enabled=False,audio_max_seconds=60,audio_upload_mib=2)
        self.headers={"Origin":self.settings.origin,"X-Shruti-Request":"1"}
        self.owner=self.client("owner")
        self.outsider=self.client("outsider")
        self.workspace=self.post("/workspaces",{"name":"Atlas tests"}).json()["id"]

    def client(self,name):
        c=TestClient(create_app(self.settings),base_url=self.settings.origin)
        c.__enter__()
        self.addCleanup(c.__exit__,None,None,None)
        r=c.post("/api/v1/auth/register",headers=self.headers,json={"email":name+"@example.invalid","name":name,"password":"fixture-only-password","accepted":True})
        self.assertEqual(r.status_code,200,r.text)
        return c

    def post(self,path,body,client=None):
        return (client or self.owner).post("/api/v1"+path,headers=self.headers,json=body)

    def get(self,path,client=None):
        return (client or self.owner).get("/api/v1"+path)

    def upload(self,name,raw,recorded=False):
        r=self.owner.post("/api/v1/audio/"+("recordings" if recorded else "upload"),headers=self.headers,data={"workspace_id":self.workspace,"rights_confirmed":"true","declared_source":"uploaded"},files={"file":(name,raw,"audio/wav")})
        self.assertEqual(r.status_code,201,r.text)
        return r.json()["items"][0]

    def test_private_versioned_dataset(self):
        first=self.upload("fixture.wav",tone(190))
        other=self.upload("duplicate.wav",tone(190),recorded=True)
        r=self.post("/hub/datasets",{"workspace_id":self.workspace,"name":"Real private test corpus","language":"hi-IN","license":"fixture rights","consent":"fixture-only consent","tags":["journalism"]})
        self.assertEqual(r.status_code,201,r.text)
        did=r.json()["dataset_id"];base="/hub/datasets/"+did
        self.assertEqual(self.get(base,self.outsider).status_code,404)
        self.assertEqual(self.post(base+"/files",{"items":[{"asset_id":first["id"]},{"asset_id":other["id"]}]},self.outsider).status_code,404)
        r=self.post(base+"/files",{"items":[{"asset_id":first["id"],"transcript_text":"Fixture only","start_ms":0,"end_ms":first["duration_ms"]},{"asset_id":other["id"],"declared_sample_rate":192000,"start_ms":0,"end_ms":999999}]})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(len(r.json()["files"]),2)
        codes={i["code"] for i in self.post(base+"/validate",{}).json()["issues"]}
        self.assertTrue({"duplicate_checksum","metadata_mismatch:sample_rate","invalid_timestamp_range","missing_transcript"}.issubset(codes),codes)
        snap=self.post(base+"/versions",{});self.assertEqual(snap.status_code,201,snap.text)
        self.assertEqual(snap.json()["version"],1)
        csv="asset_id,transcript_text,language,tags,end_ms,start_ms\n"+other["id"]+",Fixture corrected,hi-IN,news,500,0\n"
        r=self.owner.post("/api/v1"+base+"/metadata",headers=self.headers,files={"file":("metadata.csv",csv,"text/csv")})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.post(base+"/versions",{}).json()["version"],2)
        diff=self.get(base+"/compare?from_version=1&to_version=2").json()
        self.assertEqual(diff["changed"],[other["id"]])
        self.assertEqual(self.get(base+"/export?version=1").json()["manifest"]["files"][0]["links"]["download"].split("/")[1],"api")
        self.assertEqual(self.get(base+"/export?version=1",self.outsider).status_code,404)
        self.assertEqual(self.get("/hub/search?resource_type=dataset&q=private&tag=journalism").json()["total"],1)
        self.assertEqual(self.get("/hub/search?resource_type=dataset&q=private",self.outsider).json()["total"],0)
        self.assertEqual(self.get("/hub/resources?limit=1").json()["limit"],1)
        c=TestClient(create_app(self.settings),base_url=self.settings.origin)
        c.cookies.update(self.owner.cookies)
        with c:
            self.assertEqual(c.get("/api/v1"+base).json()["versions"][0]["version"],2)
            self.assertEqual(c.get("/api/v1/audio/"+first["id"]+"/download").content,tone(190))

    def test_reference_compatibility_and_project_detachment(self):
        profile=self.post("/profiles",{"name":"Profile bridge","language":"hi-IN","speaker_description":"Authorized fixture","purpose":"Integration"})
        self.assertEqual(profile.status_code,200,profile.text)
        pid=profile.json()["id"]
        self.assertIn(pid,[p["id"] for p in self.get("/profiles?kind=reference").json()["items"]])
        self.assertEqual(self.get("/profiles/"+pid).json()["id"],pid)
        self.assertEqual(self.get("/profiles/"+pid,self.outsider).status_code,404)
        self.assertEqual(self.get("/hub/search?resource_type=voice_profile&q=Profile%20bridge").json()["total"],1)
        project=self.post("/projects",{"name":"Atlas project"}).json()["id"]
        did=self.post("/hub/datasets",{"workspace_id":self.workspace,"name":"Project dataset","project_id":project}).json()["dataset_id"]
        base="/hub/datasets/"+did
        a=self.upload("project.wav",tone(211))
        self.assertEqual(self.post(base+"/files",{"items":[{"asset_id":a["id"]}]}).status_code,200)
        self.assertEqual(self.post(base+"/versions",{}).status_code,201)
        r=self.post("/projects/"+project+"/delete",{"confirm":True})
        self.assertEqual(r.status_code,200,r.text)
        self.assertIsNone(self.get(base).json()["project_id"])
        self.assertEqual(self.get(base+"/export?version=1").json()["manifest"]["project_id"],project)

    def test_batch_rollback_and_untrusted_import(self):
        a=self.upload("fixture.wav",tone(190))
        did=self.post("/hub/datasets",{"workspace_id":self.workspace,"name":"Rollback"}).json()["dataset_id"]
        base="/hub/datasets/"+did
        r=self.post(base+"/files",{"items":[{"asset_id":a["id"]},{"asset_id":"a"*32}]})
        self.assertEqual(r.status_code,404,r.text)
        self.assertEqual(self.get(base).json()["files"],[])
        r=self.owner.post("/api/v1"+base+"/metadata",headers=self.headers,files={"file":("metadata.json",'[{"asset_id":"'+a["id"]+'","url":"https://example.invalid"}]',"application/json")})
        self.assertEqual(r.status_code,422,r.text)
        self.assertEqual(self.get(base).json()["files"],[])

    def test_pinned_transcript_survives_later_revision(self):
        from shruti_backend.db import ident, digest, dumps, now
        from shruti_backend.transcription.versions import save_version
        a=self.upload("fixture.wav",tone(190))
        b=self.upload("other.wav",tone(200))
        tid,rid=ident(),ident()
        with self.owner.app.state.db.connect(write=True) as c:
            uid=c.execute("SELECT owner FROM library_audio WHERE id=?",(a["id"],)).fetchone()[0]
            c.execute("INSERT INTO transcription_requests(id,owner,workspace,source_asset,source_sha,analysis_sha,duration_ms,configuration,fingerprint,created) VALUES(?,?,?,?,?,?,?,?,?,?)",(rid,uid,self.workspace,a["id"],a["checksum"],a["analysis_checksum"],a["duration_ms"],dumps({}),digest("fixture"),now()))
            c.execute("INSERT INTO transcripts VALUES(?,?,?,?,?,?,?)",(tid,rid,uid,self.workspace,1,now(),now()))
            payload={"kind":"human_corrected","language":"hi-IN","title":"Test transcript","text":"Original fixture","words":[],"cues":[],"metadata":{"fixture":True}}
            save_version(c,tid,1,None,payload)
        did=self.post("/hub/datasets",{"workspace_id":self.workspace,"name":"Pinned","consent":"Fixture only","license":"Fixture only"}).json()["dataset_id"]
        base="/hub/datasets/"+did
        r=self.post(base+"/files",{"items":[{"asset_id":a["id"],"transcript_id":tid,"transcript_version":1}]})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.post(base+"/validate",{}).json()["issues"],[])
        self.assertEqual(self.post(base+"/files",{"items":[{"asset_id":b["id"],"transcript_id":tid,"transcript_version":1}]}).status_code,422)
        v=self.post(base+"/versions",{}).json()
        self.assertEqual(v["manifest"]["files"][0]["transcript_text"],"Original fixture")
        with self.owner.app.state.db.connect(write=True) as c:
            save_version(c,tid,2,1,{**payload,"text":"Corrected fixture"})
            c.execute("UPDATE transcripts SET current_version=2 WHERE id=?",(tid,))
        self.assertEqual(self.get(base).json()["files"][0]["transcript_text"],"Original fixture")
        self.assertEqual(self.post(base+"/files",{"items":[{"asset_id":a["id"],"transcript_id":tid,"transcript_version":2}]}).json()["files"][0]["transcript_text"],"Corrected fixture")
        self.assertEqual(self.get(base+"/export?version=1").json()["manifest"]["files"][0]["transcript_text"],"Original fixture")
        # A dataset-pinned exact library version cannot be removed.
        response=self.owner.delete("/api/v1/audio/"+a["id"]+"?confirm=true",headers=self.headers)
        self.assertEqual(response.status_code,409,response.text)
